import subprocess,time,json,uuid
from pathlib import Path
R=Path(__file__).parent;events=[];tag='pgiraffe-'+uuid.uuid4().hex[:8];net=tag+'-net';a=tag+'-a';b=tag+'-b'
image='postgres@sha256:f3bd19c606e442c3d7bdfa8002e03fe260a1023351e0ea4598032022b68dd6e3'
created=[];writers=[]
def cmd(*args,check=True):
 p=subprocess.run(list(args),capture_output=True,text=True,timeout=60)
 if check and p.returncode:raise RuntimeError(str(args)+'\n'+p.stdout+p.stderr)
 return p.stdout.strip()
def docker(*args,**kw):return cmd('docker',*args,**kw)
def sql(node,query):return docker('exec','--user','postgres',node,'psql','-X','-v','ON_ERROR_STOP=1','-At','-h','127.0.0.1','-U','postgres','-c',query)
def wait(fn,desc):
 limit=time.monotonic()+35
 while time.monotonic()<limit:
  try:
   v=fn()
   if v:return v
  except Exception:pass
  time.sleep(.15)
 raise RuntimeError('timeout '+desc)
def event(name,**data):events.append({'event':name,**data});(R/'native-syncrep.json').write_text(json.dumps(events,indent=2)+'\n')
def writer(row):
 p=subprocess.Popen(['docker','exec','--user','postgres',a,'psql','-X','-v','ON_ERROR_STOP=1','-U','postgres','-c',f"SET application_name='pgiraffe_writer_{row}'; BEGIN; INSERT INTO proof VALUES ({row}); COMMIT;"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);writers.append(p);return p
try:
 docker('network','create','--internal',net)
 docker('run','-d','--name',a,'--network',net,'--network-alias','primary','--memory=512m','--cpus=1','-e','POSTGRES_HOST_AUTH_METHOD=trust',image);created.append(a)
 wait(lambda:sql(a,'SELECT 1')=='1','primary startup')
 event('version',value=sql(a,'SELECT version()'),image=image)
 docker('exec','--user','postgres',a,'sh','-c','printf "%s\\n" "host replication postgres all trust" >> /var/lib/postgresql/data/pg_hba.conf')
 sql(a,'SELECT pg_reload_conf()');sql(a,'CREATE TABLE proof(id integer PRIMARY KEY)')
 script='mkdir -p /tmp/pgiraffe-b; chmod 700 /tmp/pgiraffe-b; pg_basebackup --checkpoint=fast -h primary -U postgres -D /tmp/pgiraffe-b -R -X stream; exec postgres -D /tmp/pgiraffe-b -c hot_standby=on -c "primary_conninfo=host=primary user=postgres application_name=b"'
 docker('run','-d','--name',b,'--network',net,'--memory=512m','--cpus=1','--user','postgres','--entrypoint','bash',image,'-ec',script);created.append(b)
 wait(lambda:sql(b,'SELECT pg_is_in_recovery()')=='t','standby startup')
 wait(lambda:sql(a,"SELECT count(*) FROM pg_stat_replication WHERE application_name='b' AND state='streaming'")=='1','streaming b')
 sql(a,"ALTER SYSTEM SET synchronous_standby_names='ANY 2 (b,c)'");sql(a,'SELECT pg_reload_conf()')
 p=writer(1)
 pid=wait(lambda:sql(a,"SELECT pid FROM pg_stat_activity WHERE application_name='pgiraffe_writer_1' AND wait_event='SyncRep'"),'first SyncRep wait')
 wait(lambda:sql(b,'SELECT count(*) FROM proof WHERE id=1')=='1','standby publishes commit')
 av=sql(a,'SELECT count(*) FROM proof WHERE id=1');bv=sql(b,'SELECT count(*) FROM proof WHERE id=1')
 assert av=='0' and bv=='1',(av,bv)
 event('waiting',primary_visible=int(av),standby_visible=int(bv),wait_event='SyncRep',required_standbys=2,connected_standbys=1)
 sql(a,f'SELECT pg_cancel_backend({int(pid)})');out,err=p.communicate(timeout=10)
 assert p.returncode==0 and sql(a,'SELECT count(*) FROM proof WHERE id=1')=='1',(out,err)
 event('cancel_wait',psql_returncode=p.returncode,stdout=out,stderr=err,primary_visible=1)
 docker('stop','-t','5',b)
 p2=writer(2)
 wait(lambda:sql(a,"SELECT pid FROM pg_stat_activity WHERE application_name='pgiraffe_writer_2' AND wait_event='SyncRep'"),'second SyncRep wait')
 assert sql(a,'SELECT count(*) FROM proof WHERE id=2')=='0'
 event('before_crash',row2_visible=0,connected_standbys=0,wait_event='SyncRep')
 docker('kill','--signal','KILL',a);out2,err2=p2.communicate(timeout=10)
 docker('start',a);wait(lambda:sql(a,'SELECT 1')=='1','restart after SIGKILL')
 visible=sql(a,'SELECT count(*) FROM proof WHERE id=2');assert visible=='1',visible
 event('after_crash_recovery',row2_visible=int(visible),writer_returncode=p2.returncode,writer_stdout=out2,writer_stderr=err2,connected_standbys=0)
 event('result',status='PASS',limit='Native PG17.6 baseline only; no Raft integration, promotion or simulated power loss. Container SIGKILL followed by local crash recovery.')
 print(json.dumps(events,indent=2))
finally:
 for p in writers:
  if p.poll() is None:p.terminate()
 for n in created:
  lp=subprocess.run(['docker','logs',n],capture_output=True,text=True);(R/(n+'.log')).write_text(lp.stdout+lp.stderr)
  docker('rm','-f','-v',n,check=False)
 docker('network','rm',net,check=False)
