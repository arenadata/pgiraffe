"""Exercise the exact allowed-floor library; capturing transport opens no sockets.

Usage: python pysyncobj_restart_vote.py --source /path/to/PySyncObj-0.3.8
The source root must contain pysyncobj/. No installed-package fallback is used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source", required=True, type=Path)
args = parser.parse_args()
source = args.source.resolve()
package = source / "pysyncobj"
manifest = json.loads(Path(__file__).with_name("pysyncobj-source-hashes.json").read_text())
for name, expected in manifest["files"].items():
    path = package / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        parser.error(f"source mismatch: {path}; expected {manifest['sha']}")
sys.dont_write_bytecode = True
sys.path.insert(0, str(source))
import pysyncobj
from pysyncobj import SyncObj, SyncObjConf
from pysyncobj.transport import Transport
from pysyncobj.node import TCPNode
assert Path(pysyncobj.__file__).resolve().parent == package
print("verified source", manifest["sha"], str(source))

class Capture(Transport):
    def __init__(self, *args):
        super().__init__(*args)
        self.sent = []
    def send(self, node, message):
        self.sent.append((node.id, message))
        return True
    def ready(self):
        return True
    def tryGetReady(self):
        pass
    def waitReady(self):
        pass
    def destroy(self):
        pass

with tempfile.TemporaryDirectory() as td:
    conf = SyncObjConf(autoTick=False, journalFile=td + "/journal", fullDumpFile=td + "/dump")
    def start():
        return SyncObj("127.0.0.1:19000", ["127.0.0.1:19001", "127.0.0.1:19002"],
                       conf=conf, transportClass=Capture)
    a = start()
    req = {"type": "request_vote", "term": 7, "last_log_term": 0, "last_log_index": 1}
    a._SyncObj__onMessageReceived(TCPNode("127.0.0.1:19001"), req)
    assert len(a._SyncObj__transport.sent) == 1
    assert a._SyncObj__transport.sent[0][1] == {"type": "response_vote", "term": 7}
    print("first vote", a._SyncObj__transport.sent)
    a._SyncObj__onMessageReceived(TCPNode("127.0.0.1:19002"), req)
    assert len(a._SyncObj__transport.sent) == 1
    print("same-process second candidate refused", True)
    a.destroy()
    b = start()
    assert b.raftCurrentTerm == 0
    print("reopened term", b.raftCurrentTerm)
    b._SyncObj__onMessageReceived(TCPNode("127.0.0.1:19002"), req)
    assert len(b._SyncObj__transport.sent) == 1
    assert b._SyncObj__transport.sent[0][1] == {"type": "response_vote", "term": 7}
    print("after restart", b._SyncObj__transport.sent)
    b.destroy()
print("PASS: exact-library handler and journal reopen; no sockets, PG or process kill")
