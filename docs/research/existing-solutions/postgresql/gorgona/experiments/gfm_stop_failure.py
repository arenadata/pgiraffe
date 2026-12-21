"""Run the pinned GFM demotion method with a mocked service stop."""
import argparse,hashlib,importlib.util,subprocess,sys
from pathlib import Path
from unittest.mock import patch
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source',required=True,type=Path,help='Checkout of psqlmaster/gorgona at 2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd')
args=parser.parse_args()
p=args.source/'plugins/gfm/gfm.py'
expected='01474a81b2bdb1f12f80f78f3803fd6a7cb4868b2f2dba67e769e54025115017'
if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
 parser.error('gfm.py is missing or does not match the pinned source hash')
sys.dont_write_bytecode=True
s=importlib.util.spec_from_file_location('gfm',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
x=m.GFM.__new__(m.GFM);x.is_witness=False;x.pg_service='isolated-fake';x.log=lambda text:None;x.role='LEADER';x.fenced=False
with patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],1)):
 x.demote_node('test failure')
assert x.role=='STANDBY' and x.fenced
print('mock systemctl returncode=1: role=STANDBY fenced=True; no real service invoked')
