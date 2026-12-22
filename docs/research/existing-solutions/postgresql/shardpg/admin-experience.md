# ShardPG / pg_partdist: Deployment and administration

English | [Русский](admin-experience.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## Distribution and configuration

Requires matching PG16 baseline + patches, patched Citus, C extensions `pg_partdist`/`pg_raft` and identity/history utilities. Makefiles install substantially more than one module; process count is not operational component count. Classes 3+4 require maintaining PG/Citus ABI, native WAL and identity formats. [Build][build], [Raft build][raft-build], [patch set][patches].

`pg_raft_initdb` takes node ID, cluster UUID and genesis voters, creates only new PGDATA and refuses existing-data adoption. Initdb/init-history do not grant membership. Node IDs/incarnations must not be copied indiscriminately; shared cluster identity differs from local replica identity. [CLI][init], [identity][identity].

Missing history/hardstate do not authorize runtime reinitialization of a past identity: generic first-bootstrap authorization unconditionally returns false here. This does not forbid controlled fresh initialization: `pg_raft_initdb` creates history only for new PGDATA, while learner STAGING has separate admission. Deleting files is not rejoin. [Runtime guard](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4520-L4552).

## Bootstrap and operation

Configure preload, node/group metadata, SQL RPC addresses and TSO; register/create shard relations and perform baseline/admission. These are source stages, not a tested deployment runbook. A PGDATA copy alone does not establish admitted data-group state. [Wiring][hook], [baseline][baseline], [proof][proof].

Observe journal head/commit, apply, PLSN/checkpoint, pending verdict, identity, divergence and effective membership separately. Ring backpressure is not an established numeric repair-cost bound. [Queue][queue], [verdict][verdict], [effective state][effective].

## Changes, repair and upgrades

The control membership machine is not a ready online-change command for arbitrary data groups. Physical baseline is a locking maintenance protocol with extra I/O; ACTIVE is not voting admission. Failure after DATA must retain divergence/pending evidence and reconcile; deleting a file is no repair procedure. [Scope][membership-scope], [admission][admission], [error][replicate].

No unified major PG/Citus upgrade, mixed WAL/patch versions, all tablespaces/forks or existing-database import procedure is established. Baseline cost, donor load, latency and RTO were not measured. Earlier module-test logs remain unchanged; no new runs.


## Unavailable lifecycle operation

In this revision, `pg_raft_group_reset` unconditionally raises FEATURE_NOT_SUPPORTED before changing groups or files: bulk reset is disabled. This establishes an unsupported operation in this API, not merely an untested administrative procedure. Preserving identity/history and scoped admission/recovery remain separate paths. [Disabled API](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32001-L32013).

## Established native-SQL limitations

For gated shard-marked relations, the utility guard rejects ordinary VACUUM, CLUSTER, CREATE INDEX and REINDEX; ANALYZE is separately allowed in this branch. These are restrictions of this native SQL entry path, not absence of all specialized maintenance APIs. The managed-cluster planner path rejects runtime writes to Citus reference tables. Active shard gating also refuses ordinary logical-replication connections: native-XID grouping is not the shard transaction contract. These are concrete differences from “one ordinary PostgreSQL”, not merely unknown compatibility. [Utility caller][utility-caller], [maintenance][maintenance-guard], [reference caller][reference-caller], [reference guard][reference-guard], [logical guard][logical-guard], [hook registration][auth-install].

[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/Makefile#L1-L76
[effective]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[init]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/tools/pg_raft_initdb#L1-L72
[membership-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[queue]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1868-L1956
[raft-build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/Makefile#L1-L70
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868
[verdict]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[maintenance-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2679-L2755

[utility-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L583-L590

[reference-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L259-L274

[reference-caller]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L326-L349

[logical-guard]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_guard.c#L551-L573

[auth-install]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L1108-L1118

**Baseline availability cost:** ordinary `ShardBaselineEmitEx` requires an independent statement without an already assigned top XID and takes `AccessExclusiveLock`; it remains held until the caller transaction ends, including END emission. Ordinary relation reads and writes are paused. Internal repair has a narrow exception to the transaction-block check, not to the assigned-XID check. This is not an online copy that leaves access uninterrupted. [Admission/locking][baseline-lock-scope].

**The divergence marker has its own persistence chain.** `ShardMarkDiverged` serializes installation with storage/conflict-replay transitions. Its writer requires `fsync=on`, writes an exclusive temporary file, syncs the file, performs durable rename and directory sync. A successfully installed marker therefore does not roll back with SQL ABORT. It is installed after an observed replication error, not as a general pre-modification intent; it does not prove that every crash after a page change leaves a marker. Nor does it repair pages. [Caller/locks][divergence-marker], [file protocol][divergence-sync].

**Native utility restrictions depend on role.** A separate replica-shell guard runs before the shard-marked whitelist check. It checks mapping/dirty-promoted state and separately handles whole-database VACUUM/ANALYZE. The replica guard deliberately does not block CREATE INDEX/REINDEX: they can participate in local schema/fileset repair before replay. This neither removes restrictions in the subsequent marked-relation branch nor certifies arbitrary follower SQL. [Replica-specific branch][replica-utility].

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930

[divergence-marker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4925-L4975

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[replica-utility]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_xid.c#L2582-L2668
