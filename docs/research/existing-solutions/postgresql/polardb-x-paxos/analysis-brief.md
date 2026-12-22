# PolarDB X-Paxos: six-question brief

English | [Русский](analysis-brief.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**Public PolarDB X-Paxos/DMA joins physical PostgreSQL WAL to a separate consensus-position log and core waiting.** Unlike Dirac payload-ledger entries, an ordinary consensus entry identifies WAL LSN/TLI: ACK must certify the corresponding physical bytes. This studies the pinned PG11.2-based fork with X-Paxos v1.9.9.8, not closed Parallel-RAFT.

## 1. How do log and WAL fit?

Core XLogFlush waits for consensus of a flushed LSN; a separate descriptor log is bound to actual WAL. Recovery gating depends on the WAL source: streaming waits for commit; local/archive separately permits checkpoint fetching and an invalid-synced-LSN initialization path. This is not a universal prohibition of all redo before consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init]. [Core][wait-fail], [bytes][byte-check], [recovery][recovery-wait].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 2. Client failover

This core downgrade path terminates PG children and restarts. Sessions break; endpoint discovery/proxy continuity are not supplied by DMA alone. [Postmaster][pm].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 3. Initial state

A physical copy and compatible WAL/consensus metadata are required. Engine learner/catch-up APIs are not PGDATA copies; complete admission/install proof remains open. [Commands][members], [backup/recovery gates][recovery].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 4. Membership

Membership changes through serialized `kConfigureChange`; timeout retains a pending request. Automatic addition follows learner → catch-up → member. This is neither proven Raft joint-consensus equivalence nor PGDATA certification. [Protocol][config-wait], [stages][config-add]. [Commands][command], [engine dispatch][members].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 5. Who replicates

Modified PG streaming carries physical WAL; X-Paxos transfers separate descriptors. Native SyncRep is not the primary consensus wait: that gate is inside XLogFlush. [WAL receiver][wal-flush], [adapter][adapter], [gate][xlog-end].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 6. Log object

Ordinary entries hold term/index/op and WAL LSN/TLI; variable operations have separate payload. This is neither SQL replication nor mandatory duplication of all WAL bytes in consensus log. [Layout][layout], [producer][producer].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).


[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[recovery-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13491-L13545
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[config-add]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L885

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329
