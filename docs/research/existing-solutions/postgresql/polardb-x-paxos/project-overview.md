# PolarDB X-Paxos: Project overview

English | [Русский](project-overview.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**Public PolarDB X-Paxos/DMA joins physical PostgreSQL WAL to a separate consensus-position log and core waiting.** Unlike Dirac payload-ledger entries, an ordinary consensus entry identifies WAL LSN/TLI: ACK must certify the corresponding physical bytes. This studies the pinned PG11.2-based fork with X-Paxos v1.9.9.8, not closed Parallel-RAFT.

## Components and roles

Postmaster manages SQL/backend/recovery and a child DMA process containing vendored C++ X-Paxos and threads. Data nodes hold PGDATA; a logger can receive logs without complete SQL state. PostgreSQL walsender/walreceiver carry physical WAL; separate consensus transport carries descriptors/operations. Descriptor copies alone do not prove user data exists. [Producer][producer], [receiver][wal-flush], [adapter][adapter], [roles][pm].

## Integration and version

**Class 4:** consensus waits, recovery gates and postmaster transitions are core mechanisms. This is neither a stock-PG extension nor only `synchronous_standby_names` configuration. `configure.in` selects PG11.2; vendored VERSION identifies X-Paxos v1.9.9.8. [PG baseline][version], [engine][engine], [wait][wait-fail].

The fork also contains distributed transaction/CSN machinery. Under default compile definitions, terminal status must be traced through CTS/CSNLOG; `TransactionIdCommitTree` at the corresponding site is behind `ENABLE_DISTR_DEBUG`. “Native PG WAL/MVCC” here means this fork, not byte/semantic compatibility with stock PG11. [Definitions][compile], [commit][commit].

## PGiraffe comparison

The commit gate lies inside native XLogFlush, while consensus retains separate index/term coordinates. Recovery/promotion and storage ACK connect to core PG; physical-repair and metadata-durability obligations remain separate. [Details](commit-barrier-analysis.md), [register](source-verification.md).


**Logger role:** a logger can initialize as a consensus peer or learner; the engine separately handles a log-type leader and automatic transfer. This does not make it an SQL data primary. Periodic engine stepdown also differs from immediate PG downgrade delivery: the relay has its own conditions. [Init][logger-init], [transfer][logger-transfer], [relay][pg-role-relay].

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[engine]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/VERSION#L1-L1
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[logger-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L896-L936

[logger-transfer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L3067-L3082
