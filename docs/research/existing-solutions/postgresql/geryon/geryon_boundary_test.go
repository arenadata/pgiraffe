package raft

import (
 "encoding/json"
 "testing"
 "github.com/GeryonProxy/geryon/internal/logger"
)
func reviewNode(t *testing.T, dir string) *Node {
 t.Helper(); l,e:=logger.New("error","text"); if e!=nil {t.Fatal(e)}
 n,e:=NewNode("127.0.0.1:2","127.0.0.1:0",nil,dir,"",nil,nil,l);if e!=nil {t.Fatal(e)}
 t.Cleanup(func(){if n.electionTimer!=nil{n.electionTimer.Stop()};n.CloseWAL()}); return n
}
func reviewMsg(kind MessageType,term uint64,v any) Message { b,_:=json.Marshal(v);return Message{Type:kind,Term:term,From:"127.0.0.1:1",Data:b} }
func TestPGiraffeVoteForgottenOnReopen(t *testing.T) {
 d:=t.TempDir();n:=reviewNode(t,d)
 n.handleMessage(reviewMsg(MsgVoteRequest,7,VoteRequest{Term:7,CandidateID:"candidateA"}))
 if n.votedFor.Load().(string)!="candidateA" {t.Fatal("first vote not granted")};n.CloseWAL()
 reopened:=reviewNode(t,d);if reopened.CurrentTerm()!=0 {t.Fatal("expected observed term reset")}
 reopened.handleMessage(reviewMsg(MsgVoteRequest,7,VoteRequest{Term:7,CandidateID:"candidateB"}))
 if reopened.votedFor.Load().(string)!="candidateB" {t.Fatal("second vote not granted")}
 t.Log("Observed same storage identity vote A then reopened vote B in term 7; no server or PostgreSQL started")
}
func TestPGiraffeEmptyAppendCommitsUnmatchedTail(t *testing.T) {
 n:=reviewNode(t,t.TempDir());n.currentTerm.Store(4)
 n.logEntries=[]Entry{{Term:1,Index:1},{Term:3,Index:2}}
 n.handleAppendEntries(reviewMsg(MsgAppendEntries,4,AppendEntries{Term:4,LeaderID:"leader",PrevLogIndex:1,PrevLogTerm:1,LeaderCommit:2}))
 if n.commitIndex.Load()!=2 {t.Fatal("expected observed commit to unmatched index2")}
 first:=<-n.applyCh;second:=<-n.applyCh
 if first.Index!=1||second.Index!=2||second.Term!=3 {t.Fatal("wrong queued prefix")}
 t.Log("Empty request matched only index1 but committed/queued local term3 index2")
}
func TestPGiraffeConflictSuffixReturnsAfterReopen(t *testing.T) {
 d:=t.TempDir();n:=reviewNode(t,d);old:=[]Entry{{Term:1,Index:1},{Term:1,Index:2}}
 if e:=n.wal.AppendBatch(old);e!=nil{t.Fatal(e)};n.logEntries=old;n.currentTerm.Store(2)
 n.handleAppendEntries(reviewMsg(MsgAppendEntries,2,AppendEntries{Term:2,LeaderID:"leader",PrevLogIndex:1,PrevLogTerm:1,Entries:[]Entry{{Term:2,Index:2}}}))
 if len(n.logEntries)!=2||n.logEntries[1].Term!=2 {t.Fatal("live suffix not replaced")};n.CloseWAL()
 r:=reviewNode(t,d)
 if len(r.logEntries)!=3||r.logEntries[1].Term!=1||r.logEntries[2].Term!=2 {t.Fatalf("unexpected reopen entries %#v",r.logEntries)}
 t.Log("Live log replaces term1/index2, but restart loads duplicate old/new index2 from append-only WAL")
}
