# euforia/sql-raft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `bb4ab091b98eaccbfa1677107f1822a6062183ae`. Scope: source trace, not product certification.

The process embeds historical HashiCorp Raft with Bolt stable/log store, file snapshots and JSONPeers. The FSM only prints commands; snapshot writes `{}` and restore does nothing. SQL/WAL are not the FSM. The build downloads unversioned raft and raft-boltdb using go get; no lockfile identifies an exact historical library revision. Modern1.7/1.8 contracts cannot silently be substituted for this old AddPeer/JSONPeers API. This is a genuine dependency-version evidence limit, not a missing toolchain excuse.

Raft observations feed stateMgr. A role event records latest state, resets a timer, then handleStateChange reads current leader and invokes PG Start/Reassign/Demote/Promote. Initial leader starts writable PG; follower initialization configures recovery. Demote stops PG and starts it following a leader; Promote runs native pg_ctl through su and waits for command completion. Successful resource action updates dbLeader and synchronizes current observed state. Failed actions are logged; the timer is not automatically reset for retry after that attempt, so eventual repair depends on later role observations. Role may change while a long basebackup/start/promote is running; no durable action epoch plus post-wait authority recheck is present in this dispatch.

configureFollower waits using a placeholder waitForMaster whose TODO does not actually probe master health. It basebacks up only if PG_VERSION is absent, then writes recovery.conf. Existing PGDATA is reused without an established rewind/divergence policy. A failed syncFromLeader start can fall through to recovery configuration; successful start waits for child completion. Direct PG clients and existing sessions are not gated by stateMgr; old-primary process/host pause or failed demotion need external fencing beyond election timeout.

Raft AddPeer/control membership is separate from completed PG backup/replay. There is no data-holder election predicate or synchronous-set transition machine linking control majority to acknowledged WAL. Stock PG WAL, streaming/replay, checkpoints, MVCC and COMMIT settings remain native; common Raft role does not certify local SQL history. Local SQL can succeed before another node is eligible to preserve it. ReadIndex and durable SQL request outcomes are absent from this management path.

State owners: Bolt holds election/log state under an unknown historical library version; JSONPeers holds peer configuration; PGDATA contains independently durable WAL/pages; role/action bookkeeping is memory. Crash after successful PG promotion before state synchronization restarts with a writable data directory and reconstructed Raft role, not an atomic control/data transaction. Recovery must reconcile those stores, and this prototype's role dispatcher alone does not establish that invariant. Snapshot `{}` is sufficient only for its empty FSM, not for database bootstrap; it should not be called a defective PG backup implementation because PG data are outside that FSM's intended scope.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Raft term / log / peers | Historical HashiCorp Bolt store, JSONPeers | Runtime passes Bolt stable/log store; Makefile downloads unversioned dependencies | Exact historical persistence/reconfiguration contract unresolved; modern API not substituted |
| Application FSM / snapshot | Print-only FSM; file SnapshotStore | FSM snapshot writes {}; Restore no-op | Empty control FSM snapshot carries no PG image/WAL or physical repair |
| Observed role / dbLeader / timer | stateMgr memory | Observation resets timer; resource success synchronizes state; error logged | No durable action epoch; failed attempt does not reset timer automatically; restart must rediscover PG reality |
| SQL data / follower configuration | PGDATA/WAL and recovery.conf; resource subprocesses | Stop/Start/Promote; basebackup only without PG_VERSION | Existing divergent PGDATA not repaired by config rewrite; no atomic control/PG install |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Sequential API indexes, not record-end LSN. |
| Q3 | No established protocol-epoch→PG-timeline mapping; actual native promotion actions are traced above. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | API command/decision boundaries, not complete native WAL records. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | Prefix identity is protocol entry identity, not (term,endLSN). |
| Q11 | Existing PGDATA reused; demote/reassign restart recovery without established rewind/rebuild. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Initial missing-PG_VERSION backup exists; no complete crash-safe admission/repair protocol. |
| Q16 | Effect/progress coupling is explicit only where traced; ordinary MVCC is separate. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [Makefile:1–21](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/Makefile#L1-L21)
- [raft/raft.go:95–113](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L95-L113)
- [raft/raft.go:180–198](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go#L180-L198)
- [raft/fsm.go:13–82](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go#L13-L82)
- [state.go:166–210](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L166-L210)
- [state.go:218–267](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/state.go#L218-L267)
- [resource/pgsql/postgres.go:135–201](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L135-L201)
- [resource/pgsql/postgres.go:283–310](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go#L283-L310)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Mechanism coverage

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| library persistence | Bolt callbacks/version not pinned by project | partial / exact historical dependency unavailable |
| PG role action | observer -> timer -> resource command | established normal path; crash/lease coupling absent |
| data eligibility | no WAL certificate before control election | absent |
| rejoin | PG_VERSION shortcut; no rewind | partial |
| snapshot | empty FSM snapshot; PG backup separate | scope boundary |


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| role event → long resource command | leader/term can change during PG action | no durable action epoch/recheck after wait shown |
| resource command error → timer loop | error logged, timer not reset by attempt | retry may require another observation |
| old PGDATA → follower recovery | PG_VERSION exists, basebackup skipped | divergence not repaired by recovery.conf rewrite |
