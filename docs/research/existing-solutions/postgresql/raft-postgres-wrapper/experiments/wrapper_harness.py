"""Run pinned upstream methods with transport/DAO doubles; no network or PG."""
import argparse,ast,hashlib,types
from pathlib import Path
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source',required=True,type=Path,help='Checkout of tarunannapareddy/raft-postgres-wrapper at 3977d25f93559bf5e33a0ff994dfed72670bda93')
args=parser.parse_args()
p=args.source/'node.py'
expected='bf8ce87e26af24b5ae716a7f4a3c8cd7b090c8aa3c14f81655729e01a67f9ed1'
if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
 parser.error('node.py is missing or does not match the pinned source hash')
t=ast.parse(p.read_text());c=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='Node')
methods=[n for n in c.body if isinstance(n,ast.FunctionDef) and n.name in ['spread_update','commit']]
ns={'LEADER':2,'utils':types.SimpleNamespace(send=lambda *a:types.SimpleNamespace(json=lambda:{'term':99,'success':False}))}
exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='Node',bases=[],keywords=[],body=methods,decorator_list=[])],type_ignores=[])),str(p),'exec'),ns)
N=ns['Node'];n=N();n.fellow=['other'];confirm=[False];n.spread_update({'term':1},confirm);assert confirm==[True];print('PASS: actual spread_update accepts truthy rejecting HTTP response')
calls=[]
class DAO:
 def create_cart(self,buyer):calls.append(buyer);return 'OK'
ns['CartDAO']=DAO
for role in [0,2]:
 n=N();n.commitIdx=0;n.log=[];n.status=role;n.staged={'query_type':'cart','query_key':'create_cart','buyer_id':7};n.commit();assert n.commitIdx==1
assert calls==[7];print('PASS control: leader DAO called once; follower advances log without DAO')
class BadDAO:
 def create_cart(self,buyer):raise RuntimeError('injected DAO failure')
ns['CartDAO']=BadDAO;n=N();n.commitIdx=0;n.log=[];n.status=2;n.staged={'query_type':'cart','query_key':'create_cart','buyer_id':7}
try:n.commit()
except RuntimeError:pass
assert n.commitIdx==1 and len(n.log)==1 and n.staged is not None
print('PASS: actual commit advances progress before injected DAO failure')
print('Boundary: AST-extracted upstream methods with fake transport/DAO; no Flask/PG cluster or real network')
