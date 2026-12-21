#!/usr/bin/env python3
"""Isolated PG 18.7 callers + actual pg_raft_wal; controllable endpoint is NOT Raft."""
import argparse, json, os, pathlib, shutil, socket, struct, subprocess, tempfile, threading, time
if not __debug__:
 raise RuntimeError('Run without Python optimization: the probe requires assertions')
ap=argparse.ArgumentParser(); ap.add_argument('--pg-bin',type=pathlib.Path,required=True); ap.add_argument('--work-dir',type=pathlib.Path,required=True);a=ap.parse_args()
a.work_dir.mkdir(parents=True,exist_ok=True); BIN=a.pg_bin.resolve(); ROOT=a.work_dir.resolve(); results=[]
SOCK=pathlib.Path(tempfile.mkdtemp(prefix='pgiraffe-cb-')); PORT='55433'
def run(args,**kw): return subprocess.run([str(x) for x in args],capture_output=True,text=True,timeout=kw.pop('timeout',30),**kw)
def sql(q,check=True):
 p=run([BIN/'psql','-X','-A','-t','-v','ON_ERROR_STOP=1','-h',SOCK,'-p',PORT,'-d','postgres','-c',q]);
 if check and p.returncode: raise RuntimeError(p.stderr)
 return p.stdout.strip()
def wait(fn,timeout=12):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  v=fn()
  if v:return v
  time.sleep(.025)
 raise TimeoutError('condition')
class Endpoint:
 def __init__(self):
  self.path=str(SOCK/'hook');self.s=socket.socket(socket.AF_UNIX);self.s.bind(self.path);self.s.listen();self.s.settimeout(.2)
  self.stop=False;self.block=None;self.hit=threading.Event();self.gate=threading.Event();self.gate.set();self.counts={};self.lock=threading.Lock();self.clients=[]
  self.thread=threading.Thread(target=self.accept,daemon=True);self.thread.start()
 def accept(self):
  while not self.stop:
   try:c,_=self.s.accept()
   except socket.timeout:continue
   except OSError:return
   self.clients.append(c);threading.Thread(target=self.serve,args=(c,),daemon=True).start()
 def serve(self,c):
  def read(n):
   b=b''
   while len(b)<n:
    x=c.recv(n-len(b))
    if not x:raise EOFError
    b+=x
   return b
  try:
   while not self.stop:
    typ,tli,seg,off,size=struct.unpack('=c3xIQII',read(24));typ=typ.decode()
    if typ=='T':read(size)
    with self.lock:self.counts[typ]=self.counts.get(typ,0)+1
    if typ==self.block:
     self.hit.set()
     if not self.gate.wait(20):
      c.sendall(b'\1')  # A stalled test must not grant permission automatically.
      continue
    c.sendall(b'\0')
  except (EOFError,OSError):pass
 def arm(self,typ):self.block=typ;self.hit.clear();self.gate.clear()
 def release(self):self.block=None;self.gate.set()
 def close(self):
  self.release();self.stop=True;self.s.close()
  for c in self.clients:
   try:c.shutdown(socket.SHUT_RDWR);c.close()
   except OSError:pass
  self.thread.join(1);pathlib.Path(self.path).unlink(missing_ok=True)
class Cluster:
 def __init__(self,name,hook=False,sync=False):
  self.data=ROOT/name;self.log=ROOT/(name+'.log');self.ep=Endpoint() if hook else None
  p=run([BIN/'initdb','-D',self.data,'-A','trust','--no-locale','--no-sync']);assert p.returncode==0,p.stderr
  cfg=f"\nlisten_addresses = ''\nport = {PORT}\nunix_socket_directories = '{SOCK}'\nshared_buffers = '16MB'\nmax_connections = 12\nwal_level = replica\nmax_wal_senders = 4\nwal_sync_method = fdatasync\nfsync = on\nsynchronous_commit = on\ncheckpoint_timeout = '1h'\nrestart_after_crash = off\n"
  if hook:cfg+=f"shared_preload_libraries = 'pg_raft_wal'\npg_raft.socket = '{self.ep.path}'\npg_raft.sync_rep = {'on' if sync else 'off'}\n"
  with (self.data/'postgresql.conf').open('a') as f:f.write(cfg)
  p=run([BIN/'pg_ctl','-D',self.data,'-l',self.log,'-w','start']);assert p.returncode==0,p.stderr
  sql('SET synchronous_commit=local; CREATE TABLE probe(k int primary key)')
 def start_insert(self,k,setting='on',method=None):
  q=f"SET application_name='cb-probe'; SET synchronous_commit={setting}; "
  if method:
   sql(f"ALTER SYSTEM SET wal_sync_method='{method}'");sql('SELECT pg_reload_conf()')
   wait(lambda:sql('SHOW wal_sync_method')==method)
   q+="SELECT current_setting('wal_sync_method'); "
  q+=f'INSERT INTO probe VALUES ({k});'
  return subprocess.Popen([str(BIN/'psql'),'-X','-A','-t','-v','ON_ERROR_STOP=1','-h',str(SOCK),'-p',PORT,'-d','postgres','-c',q],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 def pid(self):return sql("SELECT pid FROM pg_stat_activity WHERE application_name='cb-probe' AND pid<>pg_backend_pid()")
 def checkpoint_page_lsn(self):
  sql('CHECKPOINT');p=self.data/sql("SELECT pg_relation_filepath('probe')");b=p.read_bytes();return ((struct.unpack('<II',b[:8])[0]<<32)|struct.unpack('<II',b[:8])[1]) if b else 0
 def close(self):
  if self.ep:self.ep.release()
  p=run([BIN/'pg_ctl','-D',self.data,'-w','-m','immediate','stop']);assert p.returncode==0,p.stderr
  if self.ep:self.ep.close()
def finish(p):
 out,err=p.communicate(timeout=10);return dict(returncode=p.returncode,stdout=out.strip(),stderr=err.strip())
try:
 c=Cluster('native-cancel')
 try:
  sql("ALTER SYSTEM SET synchronous_standby_names='missing_peer'");sql('SELECT pg_reload_conf()');time.sleep(.2)
  p=c.start_insert(1);pid=wait(c.pid)
  wait(lambda:sql(f"SELECT wait_event FROM pg_stat_activity WHERE pid={pid}")=='SyncRep')
  before=sql('SELECT count(*) FROM probe');lsn=c.checkpoint_page_lsn();assert sql(f'SELECT pg_cancel_backend({pid})')=='t';res=finish(p);after=sql('SELECT count(*) FROM probe')
  assert (before,after)==('0','1') and lsn>0,(before,after,lsn)
  assert res['returncode']==0 and 'canceling wait for synchronous replication' in res['stderr'],res
  results.append(dict(case='native-sync-rep-cancel',hidden_before=before=='0',visible_after=after=='1',heap_page_lsn_after_checkpoint=lsn,client=res))
 finally:c.close()
 c=Cluster('hook-flush',hook=True)
 try:
  for k,method in [(2,'fdatasync'),(3,'open_datasync')]:
   c.ep.arm('F');p=c.start_insert(k,method=method);assert c.ep.hit.wait(10),'F not reached'
   assert p.poll() is None
   before=sql(f'SELECT count(*) FROM probe WHERE k={k}');pid=wait(c.pid);assert sql(f'SELECT pg_cancel_backend({pid})')=='t';time.sleep(.15)
   still_waiting=p.poll() is None;c.ep.release();res=finish(p);after=sql(f'SELECT count(*) FROM probe WHERE k={k}')
   assert before=='0' and still_waiting and after=='1',(before,still_waiting,after)
   assert res['returncode']==0 and method in res['stdout'].splitlines(),res
   results.append(dict(case='hook-flush-'+method,actual_wal_sync_method=method,hidden_before=True,cancel_did_not_release=True,visible_after_release=True,client=res))
 finally:c.close()
 c=Cluster('hook-sync-rep',hook=True,sync=True)
 try:
  c.ep.arm('C');p=c.start_insert(4);assert c.ep.hit.wait(10),'C not reached';pid=wait(c.pid)
  before=sql('SELECT count(*) FROM probe');lsn=c.checkpoint_page_lsn();assert sql(f'SELECT pg_cancel_backend({pid})')=='t';time.sleep(.15)
  still_waiting=p.poll() is None;c.ep.release();res=finish(p);after=sql('SELECT count(*) FROM probe')
  assert before=='0' and still_waiting and after=='1' and lsn>0
  results.append(dict(case='hook-sync-rep-wait',hidden_before=True,cancel_did_not_release=True,heap_page_lsn_after_checkpoint=lsn,visible_after_release=True,client=res))
  for k,setting in [(5,'local'),(6,'off')]:
   c.ep.arm('C');n=c.ep.counts.get('C',0);p=c.start_insert(k,setting=setting);res=finish(p)
   assert res['returncode']==0 and sql(f'SELECT count(*) FROM probe WHERE k={k}')=='1' and c.ep.counts.get('C',0)==n
   c.ep.release();results.append(dict(case='hook-sync-rep-bypass-'+setting,commit_hook_called=False,visible_without_commit_reply=True,client=res))
 finally:c.close()
 for result in results:
  result['hook_module_loaded']=result['case']!='native-sync-rep-cancel'
 finally_result=dict(scope='Actual PG 18.7: one native SyncRep check without hooks and five checks with original pg_raft_wal. Controllable Unix endpoint replaces Raft; no quorum/storage/failover claim.',version=run([BIN/'postgres','--version']).stdout.strip(),results=results)
 (ROOT/'results.json').write_text(json.dumps(finally_result,indent=2)+'\n');print(json.dumps(finally_result,indent=2))
finally:shutil.rmtree(SOCK,ignore_errors=True)
