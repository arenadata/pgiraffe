# ShardPG / pg_partdist: Project overview

English | [Русский](project-overview.ru.md)

**Basis:** static source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**ShardPG combines patched PG16/Citus with C extensions `pg_raft` and `pg_partdist`; its control group and data groups agree different state.** A data group binds partition-WAL records to durable RDL; replay and shard MVCC have separate boundaries. This is not a drop-in replacement for whole-instance PostgreSQL replication.

## Purpose, components and scope

`pg_partdist` captures shard-relation WAL, stores ParWAL and owns filesets, shard XIDs, visibility and replay. `pg_raft` contains consensus workers, SQL/libpq RPC, hardstate, RDL, membership and identity. Citus handles distributed execution; group 0 owns control metadata, data groups individual partition histories. One PG can lead one group and follow another: shard promotion is not instance-wide `pg_ctl promote`. [Library composition][build], [Raft][raft-build], [hook wiring][hook].

## Integration and dependencies

**Classes 3 + 4**, alongside standard workers/hooks and external SQL connections. Patches add attachment points but also change XID stamping, visibility and transaction-WAL payload. This goes beyond a stock-PG extension. PG baseline is `postgres/postgres@e9067809ee722ed18152baed2191eaf92d770b29` (16.14); the Citus gitlink is `ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`. Original gitlinks are empty and `.gitmodules` is absent; baseline and supplied patches must be considered together. [Patches/order][patches], [visibility][visibility-patch].

## What consensus establishes

An RDL event, physical bytes, an applied SQL projection and row visibility are distinct states. `commit_index` alone cannot certify local relations for reading. Bootstrap/admission additionally check the physical baseline and incarnation. [RDL contract][identity], [admission][admission].

Exact model and limits: [barriers](commit-barrier-analysis.md), [source verification](source-verification.md).


RDL is not a position-only log: `RAFT_OP_PARWAL` serializes a descriptor and a hex copy of physical bytes. Separate control entries/ingress events have different meanings. [Envelope][entry-encode], [append][entry-store].

## Processes and workers

`pg_raft` registers a topology monitor, a separate election worker in Raft mode, a maintenance worker and an apply worker inside PG. Blocking maintenance and local SQL apply are separated. `pg_partdist` adds demux, TSO heartbeat and a replay launcher with dynamic replay workers; these are not one external sidecar per group. This separation reduces heartbeat dependence on blocking maintenance, without proving absence of all starvation/deadlock cases. [Raft registration][workers], [demux][demux], [TSO][tso-worker], [launcher][launcher], [dynamic replay][replay-worker].

[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/Makefile#L1-L76
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[raft-build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/Makefile#L1-L70
[visibility-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0006-shard-visibility-hooks.patch#L1-L94

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[workers]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1045-L1095
[demux]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/worker/demux_worker.c#L123-L144
[tso-worker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/tso_client.c#L826-L841
[launcher]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L1725-L1744
[replay-worker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L1945-L1966
