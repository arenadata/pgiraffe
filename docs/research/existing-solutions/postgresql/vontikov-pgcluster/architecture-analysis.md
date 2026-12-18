# vontikov/pgcluster: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5`. Scope: source trace, not product certification.

The sentinel uses external Stoa or etcd mutex/dictionary services. Neither contains the PG data log. The etcd adapter creates a leased concurrency.Session and Mutex; Lock waits until earlier keys disappear and checks its own key survives. The library exposes Session.Done and Mutex.IsOwner for detecting/fencing ownership. The adapter does not publish the session to sentinel or watch Done; it closes session/client only on overall context cancellation. Dictionary writes use plain Put/Delete, not a transaction guarded by IsOwner. A lock-acquisition success proves ownership at that point, not an indefinite right to serve SQL.

The critical PG path is independent of that client contract. checkReplica obtains mutex then promote removes old master-info, calls PG Promote, polls until recovery ends, changes memory state to Master and writes master-info. Failure to publish after promotion leaves a local primary without successful dictionary publication. A timeout after native promotion similarly has an unknown action result. No role/lease revalidation is made after that wait. checkMaster checks only local PG Alive; while alive it does not reacquire/validate the mutex or stop PG on external session expiry. Existing sessions and direct clients can therefore continue on an old live primary when another sentinel obtains the expired lock. Source schedule, not a reproduced split-brain.

Stoa is now read at the exact declared module v0.0.0-20210510162611-811098950613, checksum h1:3nPKXarQzPWKrjWQidqbroVDUI7mNtjnFb2xcXf+V9s=. Its client sends a stable client ID with TryLock/Unlock; retries RPC errors and pings to refresh ownership. FSM mutex record contains locked, lockedBy, touched and payload; expiration can unlock records. Snapshot serialization includes ownership/touched but omits payload. This local module trace does not establish all server consensus/time semantics. The upstream Git remote is unavailable to this run (authentication prompt failure); no full immutable commit expansion was invented. The package checksum pins the downloaded evidence.

follow gets master dictionary, skips work if host/port unchanged, otherwise Stop → Backup → Start. Unlike sql-raft this path calls backup when the primary changes, offering a rebuild route. PG Promote writes a trigger file and polls InRecovery; backup is a separate operation. Rebuild removes divergent local state but requires source authority, completion and admission before traffic; it cannot fence a still-running remote old primary. No WAL-prefix eligibility check precedes mutex competition/promotion; externally configured synchronous replication must be analyzed with candidate selection, not assumed.

Stable states are external control metadata, local PGDATA, and volatile sentinel state/masterInfo. Crash after remove-master-info before promotion harms availability; after promotion before publication can expose unadvertised writable PG. Restart reconstructs local role/metadata independently; no atomic control/data commit exists. Stoa/etcd snapshots restore control state, not PGDATA. Native MVCC/read snapshots and SyncRep remain ordinary PG; gateway is control HTTP, not SQL outcome/session dedup. A linearizable dictionary read is not a fresh SQL read barrier.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Mutex ownership | External etcd concurrency.Session/Mutex or Stoa client-ID mutex | etcd lease/key acquisition; Stoa owner ID/ping/expiration | Adapter does not deliver session.Done to sentinel; a live Master only checks PG Alive |
| master-info dictionary | External etcd KV or Stoa dictionary | Plain Put/Delete separate from mutex; promotion removes then republishes info | No owner-guarded atomic lease+publication transaction; failure after promote leaves unadvertised primary |
| Sentinel role / masterInfo | Process-local state and cached host/port | promote changes state after InRecovery wait; follow skips unchanged host/port | Not durable workflow progress; PG promotion may finish before failed publication/timeout |
| PG data / follow generation | Local PGDATA/WAL; native trigger promotion and Backup | Master change executes Stop→Backup→Start | Rebuild can repair local divergence; control snapshots do not install PGDATA or fence remote old primary |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Answers for PGiraffe

| Q | Disposition |
| --- | --- |
| Q1 | No native WAL header change; command/control representation. |
| Q2 | Mutex/dictionary API exposes no replicated-log index; server representation external. |
| Q3 | No established protocol-epoch→PG-timeline mapping; actual native promotion actions are traced above. |
| Q4 | Specific stores and durable/volatile boundary traced above. |
| Q5 | Mutex/dictionary operations; server entry boundary unavailable. |
| Q6 | No native term-start WAL record; library/no-op evidence is separate. |
| Q7 | No dedicated native WAL consensus resource manager established. |
| Q8 | No term-to-native-WAL map supplied. |
| Q9 | Snapshot/config recovery limits above; no native checkpoint certificate. |
| Q10 | No local protocol entry identity; PG data eligibility remains separate from mutex ownership. |
| Q11 | Stop/Backup/Start rebuild on master change; no enforced lease-loss fence for live old primary. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Native backup is a separate rebuild operation; no atomic control/data admission certificate. |
| Q16 | Native PG COMMIT/MVCC remain independent from mutex and dictionary publication. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [internal/storage/etcd.go:34–88](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L34-L88)
- [internal/storage/etcd.go:104–138](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L104-L138)
- [internal/storage/stoa.go:28–90](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/stoa.go#L28-L90)
- [internal/sentinel/sentinel.go:267–360](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L267-L360)
- [internal/sentinel/sentinel.go:361–398](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L361-L398)
- [internal/pg/pg.go:310–365](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/pg/pg.go#L310-L365)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Mechanism coverage

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| mutex contract | etcd lease/key check; Stoa owner ID/ping/expiration | partial; not a PG fence |
| lease-loss enforcement | checkMaster only PG Alive; no Session.Done consumer | absent in traced master path |
| promotion publication | native promote before dictionary Put | partial; crash window explicit |
| rebuild | Stop/Backup/Start on master change | established normal path |
| data eligibility | mutex acquisition without WAL prefix predicate | absent |


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| lease expires → PG Alive check | external ownership gone, PG still writable | no session-loss stop in traced Master path |
| native promotion → dictionary failure | primary exists but publication failed | reconcile before assuming no leader/action |
| master change → Stop/Backup/Start | local rebuild separate from control store | can repair local copy; cannot fence remote primary |
