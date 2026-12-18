#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "raft_core.h"
static PgRaftVoteResp vr;
static PgRaftAppendResp ar;
static unsigned applied;
static bool fail_meta(uint64_t t,int32_t v,void*c){(void)t;(void)v;(void)c;return false;}
static void vote(int d,const PgRaftVoteResp*r,void*c){(void)d;(void)c;vr=*r;}
static void append(int d,const PgRaftAppendResp*r,void*c){(void)d;(void)c;ar=*r;}
static void apply(const PgRaftLogEntry*e,void*c){(void)c;applied=(unsigned)e->index;}
int main(void){
 int ids[]={1,2,3}; PgRaftCallbacks cb={0}; cb.persist_meta=fail_meta;cb.send_vote_resp=vote;cb.send_append_resp=append;cb.on_apply=apply;
 PgRaftCore *r=pg_raft_core_create(1,ids,3,500,100,0,&cb,NULL);
 PgRaftVoteReq v={0};v.term=1;v.candidate_id=2;
 pg_raft_core_handle_vote_req(r,2,&v,1000);
 assert(vr.vote_granted); puts("REPRODUCED: vote granted after persist_meta returned false");
 pg_raft_core_destroy(r);
 r=pg_raft_core_create(1,ids,3,500,100,0,&cb,NULL);
 PgRaftLogEntry e[2];memset(e,0,sizeof(e));e[0].index=1;e[0].term=1;e[1].index=2;e[1].term=2;
 assert(pg_raft_core_restore(r,2,0,e,2));
 PgRaftAppendReq a={0};a.term=3;a.leader_id=2;a.prev_log_index=1;a.prev_log_term=1;a.leader_commit=2;
 pg_raft_core_handle_append_req(r,2,&a,2000);
 assert(ar.success && ar.match_index==2 && applied==2);
 puts("REPRODUCED: empty AppendEntries matching only index 1 reports/applies local index 2");
 pg_raft_core_destroy(r);return 0;
}
