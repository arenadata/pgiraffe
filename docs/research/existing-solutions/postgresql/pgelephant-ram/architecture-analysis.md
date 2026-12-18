# pgElephant/ram: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; source pin `be10315f3dd94f5492a26c596787b36d1410c2f6`. Scope: source trace, not product certification.

ramd is a native C HA daemon using libpq to bundled pgraft SQL APIs. This older bundled Go engine uses MemoryStorage, unlike standalone pgraft's persistent wrapper. Ready SetHardState/Append affect memory only. It misinterprets HardState.Vote as leader identity and publishes that value into shared state; a vote for a candidate is not an election victory. A PG restart can erase term/vote history.

The failover gate calls ramd_cluster_has_quorum: any positive pgraft leader ID is sufficient; otherwise a health API or majority count of healthy daemon nodes is accepted. Therefore the gate is not proof of a fresh control-quorum round trip. select_new_primary chooses the healthy standby with highest reported current_wal_lsn. A scalar maximum among reachable nodes does not prove possession of every acknowledged transaction, common timeline ancestry or eligibility under a synchronous-set transition.

Promotion continues after stop_replication_on_node fails, calls ramd_postgresql_promote(config), updates role and then validates. The selected node ID and config-based local promotion target must be aligned by deployment; this call itself does not send an atomic consensus decision plus remote data certificate. Stopping replication on the candidate does not fence the unreachable former primary. Existing sessions/direct clients and paused hosts remain outside the checked gate.

Native streaming/sync settings, backup/basebackup and role orchestration are separate stores/actions. Raft peer addition is not PGDATA installation or data-voter admission. The bundled engine does not preserve a durable control snapshot, and native backup does not restore lost votes. Crash after successful PG promotion before daemon state update needs reconciliation rather than blind repeat. No verified lease/stop-before-promotion recovery protocol or SQL ReadIndex barrier emerged from the traced gate. These are source-derived boundaries; no daemon/privileged scripts or failover test was run.

## State, failures and recovery

| State | Owner / store | Mutation and durability | Recovery / snapshot / regression boundary |
| --- | --- | --- | --- |
| Bundled vote / entries / commit | Older Go pgraft etcd MemoryStorage | Ready SetHardState/Append mutate memory; Vote published as leader ID | PG restart loses control promises/log; no durable bundled control snapshot |
| Daemon primary / failover state | ramd cluster/context memory; SQL observations | Health/leader-ID gate; max reachable standby LSN then native promote | No atomic control decision/data certificate; actual role may differ after crash before daemon update |
| SQL data / recovery / backup | Native PGDATA/WAL and separate daemon actions | Streaming/sync settings, stop-replication, promotion/basebackup | Native backup does not restore lost votes; candidate stop-replication does not fence former primary |
| Membership / bootstrap | Bundled pgraft APIs and daemon peer metadata | Peer operations separate from PG data catch-up | No complete control-plus-PG state installation/admission established |

Rows name the actual traced states; missing or unavailable mechanisms are not replaced with an assumed recovery contract.

## Protocol evidence and PostgreSQL boundary

Figure 2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 state-complete snapshot and §8 reads/retries are separate obligations. The trace above distinguishes established callback order from absent/unavailable mechanisms. No claim is made that library choice proves its adapter, or that a successful local SQL COMMIT proves a remote quorum. The traced integration points are the command/storage/worker or lifecycle APIs identified above. This review does not independently audit every native WAL, buffer/checkpoint, MVCC/ProcArray, streaming or physical-recovery mechanism; fork-specific behavior must be established separately. No equivalence between callback completion and native SQL visibility is inferred.

## Mechanism coverage

| Requirement | Implementation / error-restart boundary | Evidence status |
| --- | --- | --- |
| stable control state | MemoryStorage reset; Vote mistaken for leader | absent |
| fresh failover authority | positive leader ID / health fallback | partial / no fresh proof |
| data eligibility | max reachable standby LSN; no certified prefix | partial |
| fencing | stop replication failure tolerated; old primary not fenced by candidate stop | partial |
| recovery/snapshot | PG backup separate from volatile control state | partial |

Statuses apply to the stated paths, not product certification. Uninspected library behavior is not promoted to an established guarantee.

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
| Q11 | No native divergent-primary rewind policy in this path. |
| Q12 | No native speculative WAL admission bound supplied. |
| Q13 | No measured rewind/rebuild trade-off. |
| Q14 | Command apply does not solve native speculative-page persistence. |
| Q15 | Data-complete install absent/unavailable as specified above. |
| Q16 | Effect/progress coupling is explicit only where traced; ordinary MVCC is separate. |
| Q17 | No native ReadIndex-to-MVCC snapshot contract established. |
| Q18 | No native publication-gap mechanism established. |
| Q19 | No standby lock/read-wait protocol supplied. |
| Q20 | No native inherited-WAL-suffix certification supplied. |

## Immutable evidence

- [pgraft/src/pgraft_go.go:273–302](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L273-L302)
- [pgraft/src/pgraft_go.go:1577–1626](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L1577-L1626)
- [ramd/src/ramd_pgraft.c:155–220](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_pgraft.c#L155-L220)
- [ramd/src/ramd_cluster.c:164–191](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_cluster.c#L164-L191)
- [ramd/src/ramd_failover.c:53–115](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L53-L115)
- [ramd/src/ramd_failover.c:159–201](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L159-L201)
- [ramd/src/ramd_failover.c:212–260](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L212-L260)

## Validation and remaining work

No end-to-end PostgreSQL/Raft cluster, power-loss, SQL failover or membership fault test was run for this specimen in this pass. Source searches include built objects and both interface sides shown above. Absence of a connected path is a bounded negative finding, not a completed implementation audit. Remaining: exercise available working paths with exact dependency versions; unresolved unavailable engine components cannot be inferred from call names.


## Crash/error windows

Source-derived schedules; these are not executed fault tests.

| Boundary | Durable/volatile state | Recovery / invariant |
| --- | --- | --- |
| vote → PG restart | MemoryStorage gone | same identity lacks previous durable promise |
| old primary unreachable → promotion | reachable candidate maximum LSN only | no certified-history intersection or old-primary fence |
| PG promotion → daemon publication | PG role changed before control completion | restart reconciliation required; no atomic cross-store transaction |
