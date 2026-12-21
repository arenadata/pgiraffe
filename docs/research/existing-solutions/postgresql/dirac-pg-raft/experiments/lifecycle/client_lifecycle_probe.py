"""Exercise libpq over Dirac's real epoll proxy during a controlled handover."""
import argparse,ctypes as C,getpass,json,subprocess,time
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('--probe',required=True);parser.add_argument('--pg-install',required=True)
parser.add_argument('--install-layout',required=True);parser.add_argument('--work-dir',required=True)
a=parser.parse_args(); work=Path(a.work_dir)
work.mkdir(parents=True,exist_ok=True)
assert not any(work.iterdir()), 'Use a new empty work directory'
pq=C.CDLL(str(Path(a.pg_install)/'lib/libpq.so.5'))
for name,restype,argtypes in [('PQconnectdb',C.c_void_p,[C.c_char_p]),('PQstatus',C.c_int,[C.c_void_p]),('PQexec',C.c_void_p,[C.c_void_p,C.c_char_p]),('PQresultStatus',C.c_int,[C.c_void_p]),('PQntuples',C.c_int,[C.c_void_p]),('PQnfields',C.c_int,[C.c_void_p]),('PQgetisnull',C.c_int,[C.c_void_p,C.c_int,C.c_int]),('PQgetvalue',C.c_char_p,[C.c_void_p,C.c_int,C.c_int]),('PQerrorMessage',C.c_char_p,[C.c_void_p]),('PQresultErrorField',C.c_char_p,[C.c_void_p,C.c_int]),('PQclear',None,[C.c_void_p]),('PQfinish',None,[C.c_void_p])]:
 f=getattr(pq,name);f.restype=restype;f.argtypes=argtypes
conns=[]
def connect():
 conn=pq.PQconnectdb(f'host=127.0.0.1 port=27450 dbname=postgres user={getpass.getuser()} connect_timeout=10'.encode())
 assert pq.PQstatus(conn)==0,pq.PQerrorMessage(conn)
 conns.append(conn);return conn
def query(conn,sql,allow_failure=False):
 r=pq.PQexec(conn,sql.encode());status=pq.PQresultStatus(r) if r else None
 state=pq.PQresultErrorField(r,ord('C')) if r else None
 data={'status':status,'sqlstate':state.decode() if state else None,'connection_status':pq.PQstatus(conn),'rows':[]}
 if status==2:
  data['rows']=[[None if pq.PQgetisnull(r,i,j) else pq.PQgetvalue(r,i,j).decode() for j in range(pq.PQnfields(r))] for i in range(pq.PQntuples(r))]
 if status not in [1,2]:data['error']=pq.PQerrorMessage(conn).decode()
 if r:pq.PQclear(r)
 if not allow_failure:assert status in [1,2],data
 return data
def wait_file(name,timeout=140):
 until=time.monotonic()+timeout
 while time.monotonic()<until:
  if (work/'error.json').exists():raise RuntimeError((work/'error.json').read_text())
  if (work/name).exists():return json.loads((work/name).read_text())
  if proc.poll() is not None:raise RuntimeError(f'cluster process exited {proc.returncode}')
  time.sleep(.1)
 raise TimeoutError(name)
result={}; start=time.monotonic()
with (work/'cluster.log').open('w') as log:
 proc=subprocess.Popen([a.probe,str(work),a.install_layout],stdout=log,stderr=subprocess.STDOUT)
 try:
  result['configuration']=wait_file('ready.json')
  c=connect()
  query(c,'CREATE TABLE lifecycle_rows(id integer PRIMARY KEY)')
  query(c,'INSERT INTO lifecycle_rows VALUES (1)')
  query(c,"SET lifecycle.token = 'before'; CREATE TEMP TABLE lifecycle_temp(x int); PREPARE lifecycle_prepared AS SELECT 1")
  result['before']=query(c,"SELECT current_setting('lifecycle.token'),to_regclass('pg_temp.lifecycle_temp') IS NOT NULL,(SELECT count(*) FROM pg_prepared_statements WHERE name='lifecycle_prepared')")['rows']
  query(c,'BEGIN');query(c,'INSERT INTO lifecycle_rows VALUES (2)')
  (work/'stepdown').touch();result['handover']=wait_file('changed.json')
  result['old_connection']=query(c,'SELECT 1',True)
  assert result['old_connection']['status'] not in [1,2],result
  assert result['old_connection']['connection_status']==1,result
  assert result['old_connection']['sqlstate'] is None,result
  new=connect()
  result['after']=query(new,"SELECT (SELECT count(*) FROM lifecycle_rows WHERE id=1),(SELECT count(*) FROM lifecycle_rows WHERE id=2),current_setting('lifecycle.token',true),to_regclass('pg_temp.lifecycle_temp') IS NOT NULL,(SELECT count(*) FROM pg_prepared_statements WHERE name='lifecycle_prepared'),pg_is_in_recovery()")['rows']
  assert result['before']==[['before','t','1']],result
  assert result['after']==[['1','0',None,'f','0','f']],result
  result['passed']=True
 finally:
  for conn in conns:pq.PQfinish(conn)
  (work/'stepdown').touch();(work/'stop').touch()
  try:result['cluster_exit']=proc.wait(timeout=45)
  except subprocess.TimeoutExpired:
   proc.terminate();result['cluster_exit']=proc.wait(timeout=15)
  result['seconds']=round(time.monotonic()-start,2)
  (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
assert result.get('passed') and result['cluster_exit']==0,result
print(json.dumps(result,indent=2))
