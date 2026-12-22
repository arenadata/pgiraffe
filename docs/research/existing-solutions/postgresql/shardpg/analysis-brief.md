# ShardPG / pg_partdist: six-question brief

English | [Русский](analysis-brief.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**ShardPG combines patched PG16/Citus with C extensions `pg_raft` and `pg_partdist`; its control group and data groups agree different state.** A data group binds partition-WAL records to durable RDL; replay and shard MVCC have separate boundaries. This is not a drop-in replacement for whole-instance PostgreSQL replication.

## 1. How do log and WAL fit?

ParWAL stores the physical shard history; RDL stores descriptor plus hex-encoded physical payload and separate ingress/commit events. Replay and shard visibility advance separately. [Mechanism][identity], [flush][flush].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 2. Client failover

Roles change per group, not for the whole PG. Citus and metadata supply routing; the local hook may reject a remote write instead of forwarding it. Session transfer and general request dedup are not established. [Caller][router-caller], [remote branch][router].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 3. Initial state

A maintenance physical baseline, replay/checkpoint and identity-bound receipt are required. An RDL snapshot alone is not a relation copy. [Baseline][baseline], [admission][admission].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 4. Membership

Effective/committed configurations and both majorities exist; admin support is limited to the control group. Learner ACTIVE and voting admission are separate transitions. [Machine][effective], [scope][membership-scope].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 5. Who replicates

The data-group path uses ParWAL and custom Raft over SQL/libpq RPC. Whole-instance native PG streaming does not describe this design; native COMMIT/PREPARE and local WAL are reused. [Wiring][hook], [transport][proto].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 6. Log object

Consensus covers group operations: ParWAL entries contain a descriptor and physical bytes in hex; control entries contain control metadata. Ingress evidence is a separate local event; an entry is not one SQL statement or native WAL record. [Types/contract][identity], [writer][rdl], [payload envelope][entry-encode].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).


[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[effective]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585
[flush]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2533-L2607
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[proto]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15430-L15542
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[router]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/router/write_router.c#L119-L179
[router-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L356-L407

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
