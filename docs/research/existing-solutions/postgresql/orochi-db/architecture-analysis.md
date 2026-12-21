# howlerops/orochi-db: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `38f0228648b344829ce62b0a27286fe1067d66f2`. Scope: source trace, not product certification.

There are two materially different builds. Default PGXS objects select success-returning Raft stubs; `RAFT_INTEGRATION` selects the custom protocol/worker. Neither should inherit the other's contract. Business SQL runs on participant PostgreSQL servers over libpq. The coordinator PREPAREs participants, proposes PREPARE/COMMIT/ABORT decisions, then executes COMMIT PREPARED or ROLLBACK PREPARED. The payload is a GID plus decision text, not WAL or the complete participant state.

**Actual process boundary:** `local_raft_node` is static process-local state, assigned by `orochi_raft_worker_main` only. Shared memory publishes leader/term/commit counters, not a request queue. Normal executor backends call `orochi_raft_prepare_transaction`, `commit_transaction`, and `abort_transaction`; all three delegate to `orochi_raft_submit_transaction`. It first checks shared leadership and then rejects NULL `local_raft_node`. The worker loop ticks Raft and updates shared state, without consuming backend submissions. Search scope: extension C/header references, submit/worker assignments, shared-state structure and transaction tracker; no alternative queue/latch/shared-command submission path was found. Thus the optional full code does not establish a working backend-to-worker decision proposal. Snapshot/RPC SQL functions requiring the local pointer have the same process boundary.

The backend still proceeds: PREPARE logging is best effort; COMMIT logging failure, wait timeout and nonleader state all allow participant COMMIT PREPARED. After one participant commits, failure to contact another raises ERROR, leaving a mixed committed/prepared outcome. PostgreSQL preserves each prepared transaction using its own 2PC/WAL state, but native rollback of the coordinator cannot undo an already completed participant commit. A GID/status hash in process memory is not a durable recovery decision.

Even an in-worker submit has distinctions: tracker records index, term and command hash; wait may verify these against the log if the local node exists, but backend fallback treats index advancement as success. Apply updates volatile tracking and invokes an optional callback; it does not itself enumerate and resolve `pg_prepared_xacts`. This source review establishes no durable startup reconciliation linking the original participant set, decision and outcomes. It does not claim that every auxiliary transaction-manager API was dynamically exercised.

Independent protocol issues remain relevant even though backend integration is disconnected. Append/matching and current-term commit checks live in custom raft.c. Hard-state and log persistence can warn and return void after failed I/O, so a subsequent protocol response does not imply stable term/vote/log. Hard state is overwritten in place. Membership peer changes are direct API operations, not evidence of a committed joint transition. Snapshot APIs move arbitrary supplied bytes and log boundaries, without a complete PG prepared/data-state install contract.

Backend read-index fallback merely returns shared last_committed_index; it performs no quorum authority round trip and does not tie a PG transaction snapshot to an applied decision. Direct SQL visibility, fencing, promotion and client retry/dedup remain independent. Failure schedule: normal leader backend → participant PREPARE succeeds → proposal returns false because local pointer is NULL → first COMMIT PREPARED succeeds → coordinator crashes before second commit. Durable first outcome and second prepared state survive without an established quorum decision/reconciler. This is a reachable source-derived schedule, not an executed cluster fault.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| term / votedFor | Custom RaftNode in worker; hard-state file | In-place file write/fsync; persistence returns void and warns on failure | Durable-before-response is not enforced on error; file state is separate from participant WAL |
| Decision entries / commit / applied | Worker Raft log file plus in-memory RaftLog cursors | Log write/fsync can warn and return void; apply callback updates tracking | Normal backends and peer SQL RPCs cannot reach worker-local node; complete working recovery path absent |
| GID → index/term/hash/status | transaction_tracker hash_create in process TopMemoryContext | Process-local mutation under named LWLock; not a shared/durable hash | Lost on process restart; no state-complete prepared-outcome snapshot or durable resolver established |
| Participant effects / prepared transactions | Each remote PGDATA/WAL; coordinator current_dtxn in backend memory | Native PREPARE/COMMIT PREPARED per participant; fail-open decision gate | Prepared states survive PG recovery; committed participant cannot be undone by coordinator rollback; original participant/outcome reconciliation not established |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

Native PREPARE/COMMIT PREPARED state belongs to each participant's PostgreSQL WAL/2PC recovery, not to the worker's process-local transaction tracker.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| backend decision submission | all prepare/commit/abort wrappers use worker-local NULL node | absent connected path |
| decision before participant effect | executor continues on proposal/wait/nonleader failure | absent mandatory barrier |
| Figure2 stable state | void persistence warning; callers can continue | partial / failure gap |
| 2PC restart | PG participant prepared state; no established durable decision resolver | partial |
| §8 reads | backend shared-index fallback has no quorum round trip | absent SQL barrier |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | Protocol term separate from timeline; native promotion mapping absent. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | API command/decision boundaries, not complete native WAL records. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | No native divergent-primary rewind policy in this path. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Data-complete install absent/unavailable as specified above. |
| Q16 | Native participant PREPARE/COMMIT PREPARED are real, but disconnected/fail-open decision gate does not enforce quorum first. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [extensions/postgres/Makefile:59–66](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59-L66)
- [extensions/postgres/src/consensus/raft_integration.c:81–101](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L81-L101)
- [extensions/postgres/src/consensus/raft_integration.c:201–276](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L201-L276)
- [extensions/postgres/src/consensus/raft_integration.c:324–377](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L324-L377)
- [extensions/postgres/src/consensus/raft_integration.c:465–596](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L465-L596)
- [extensions/postgres/src/consensus/raft_integration.c:600–654](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L600-L654)
- [extensions/postgres/src/consensus/raft_integration.c:1369–1380](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1369-L1380)
- [extensions/postgres/src/executor/distributed_executor.c:1560–1685](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/executor/distributed_executor.c#L1560-L1685)
- [extensions/postgres/src/consensus/raft.c:669–722](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L669-L722)
- [extensions/postgres/src/consensus/raft.c:1818–1857](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1818-L1857)
- [extensions/postgres/src/consensus/raft_log.c:481–513](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_log.c#L481-L513)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Closed peer-RPC and tracker trace

The worker sends RequestVote through libpq SELECT orochi.raft_request_vote. Its SQL definition binds to orochi_raft_request_vote_sql; a regular remote backend reaches the same worker-local NULL guard and ERRORs. AppendEntries uses the same SQL transport/guard. The missing bridge therefore blocks incoming inter-worker RPC as well as backend proposals in this optional build. On SQL error the sender marks peer inactive and returns a default response. Transaction tracking uses hash_create in TopMemoryContext; a named LWLock does not make that hash shared. Shared commit counters cannot replace decision delivery or durable prepared-outcome recovery.

- [sender vote](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1655-L1696)
- [sender append](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1740-L1788)
- [SQL bindings](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/sql/orochi--1.0.sql#L940-L958)
- [receiver vote](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1607-L1634)
- [receiver append](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L1665-L1684)
- [tracker](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L800-L823)


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| PREPARE → failed proposal | participants durable prepared; no quorum decision | executor proceeds, so decision-before-effect not enforced |
| first COMMIT PREPARED → coordinator crash | one participant committed, another prepared | native rollback cannot undo first; durable resolver not established |
| term/vote write failure → response | persistence warns/void; memory may advance | Figure2 stable-state premise unavailable on error |
