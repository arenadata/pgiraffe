# ShardPG / pg_partdist: User experience

English | [Русский](user-experience.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## User workflow

The application uses PG protocol via Citus/a chosen PG and executes SQL on registered shard relations. A group leader is not a PG primary; group-0 elections alone promise no global writable endpoint. ExecutorStart calls the routing hook, but its remote branch returns an error; Citus plans may bypass that check and be handled by Citus. RouteWriteRequest's existence does not establish transparent forwarding. [Caller][router-caller], [branches][router].

## Visibility and compatibility

Shard tuple XIDs are not native XIDs. With TSO, timestamp snapshots apply; strict mode refuses missing timestamps and SERIALIZABLE is rejected. This matters for “one PG” usability: protocol compatibility does not preserve every ordinary isolation/locking expectation. [Gate][access], [MVCC][mvcc], [kernel visibility][visibility-patch]. PREPARE needs its own participant/verdict lifecycle. [Prepared][prepared], [verdict][verdict].

## Failover and retry

Changing group leadership does not move a backend, temporary objects or an open transaction. A lost SQL COMMIT reply cannot be interpreted as rollback from connection error alone. Internal operation/admission IDs are not a universal client-request dedup/result API. No such general mechanism is established in the inspected routing/transaction paths. No drivers or exceptions were exercised.

Read guards and TSO do not prove per-request ReadIndex for arbitrary SQL/direct access; the contract depends on mode and control-projection freshness. Full authority/snapshot/lock composition remains open. [Apply ordering][apply], [read gate][access].

## PGiraffe assessment

Benefits: group-specific fail-closed writes, separate terminal verdicts and a concrete shard-baseline repair mechanism. Costs: schema registration, TSO, Citus, changed SQL semantics and endpoint setup. The product contract is more complex than one PG; reuse needs explicit supported-SQL scope.


## Boundaries of the SQL contract

A group-level fresh quorum barrier is implemented, but its public wrapper is an administrative standalone API, not automatic ReadIndex for every SELECT. Internal DTX command/outcome identity is not a universal SQL retry API. PREPARE warns about mixed managed/unmanaged shard writes and may not detect ordinary unmanaged tables; their atomicity cannot follow from a shard verdict. [Read API][read-api], [DTX caller][command-quorum], [scope][mixed-scope].

## Established native-SQL limitations

For gated shard-marked relations, the utility guard rejects ordinary VACUUM, CLUSTER, CREATE INDEX and REINDEX; ANALYZE is separately allowed in this branch. These are restrictions of this native SQL entry path, not absence of all specialized maintenance APIs. The managed-cluster planner path rejects runtime writes to Citus reference tables. Active shard gating also refuses ordinary logical-replication connections: native-XID grouping is not the shard transaction contract. These are concrete differences from “one ordinary PostgreSQL”, not merely unknown compatibility. [Utility caller][utility-caller], [maintenance][maintenance-guard], [reference caller][reference-caller], [reference guard][reference-guard], [logical guard][logical-guard], [hook registration][auth-install].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[prepared]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L427-L460
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[router-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L356-L407
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385
[visibility-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0006-shard-visibility-hooks.patch#L1-L94

[mixed-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L354-L372

[read-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26529-L26554

[command-quorum]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L38505-L38543

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[utility-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L583-L590

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[reference-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L326-L349

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[auth-install]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L1108-L1118

**The automatic query gate differs from a fresh quorum barrier.** `ShardGuardCheckPlan` invokes `ShardReplicaAccessGate` for relation entries in the plan rtable; a pure SELECT may first wait for ingress reconciliation. On the inspected managed-shard path, `ShardLeaderGate` uses rendezvous callbacks to check local role/readiness and `service_ready_term == current term`. In the warm path this reads locked local state rather than issuing a new `group_read_barrier_probe` network quorum for every SELECT. The service term is published after successful promotion/catch-up checking. Cold restoration, overrides and other SQL paths have separate conditions. This establishes a local service gate, not ReadIndex or complete snapshot/lock semantics. [Query caller][query-access-caller], [gate][local-service-gate], [role state][local-role-state], [service getter][service-check], [publication][service-publish], [wiring][role-hook-wiring].

**Baseline availability cost:** ordinary `ShardBaselineEmitEx` requires an independent statement without an already assigned top XID and takes `AccessExclusiveLock`; it remains held until the caller transaction ends, including END emission. Ordinary relation reads and writes are paused. Internal repair has a narrow exception to the transaction-block check, not to the assigned-XID check. This is not an online copy that leaves access uninterrupted. [Admission/locking][baseline-lock-scope].

**Native utility restrictions depend on role.** A separate replica-shell guard runs before the shard-marked whitelist check. It checks mapping/dirty-promoted state and separately handles whole-database VACUUM/ANALYZE. The replica guard deliberately does not block CREATE INDEX/REINDEX: they can participate in local schema/fileset repair before replay. This neither removes restrictions in the subsequent marked-relation branch nor certifies arbitrary follower SQL. [Replica-specific branch][replica-utility].

[query-access-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L473-L498

[local-service-gate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L795-L870

[local-role-state]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31203-L31260

[service-check]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L31367-L31383

[service-publish]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L17713-L17735

[role-hook-wiring]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1103-L1118

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
