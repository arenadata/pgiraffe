# PolarDB X-Paxos: component architecture

English | [Русский](architecture-overview.ru.md)

**Basis:** static source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

```mermaid
flowchart TB
 C["SQL client / external endpoint policy"] --> PG["PolarDB PG core: SQL / CTS-CSN state"]
 PG --> WAL["Physical WAL / local flush"]
 WAL --> DMA["DMA process + X-Paxos: position descriptors"]
 WAL -->|"modified PG streaming"| PW["Peer PG walreceiver: physical WAL + fsync"]
 DMA <-->|"consensus entries / ACK"| PD["Peer DMA: check named WAL + descriptor flush"]
 PW --> PD
 DMA -->|"consensus LSN releases XLogFlush"| PG
 PD --> G["Streaming recovery consensus gate"]
 PW --> G
 G --> DATA["Peer PGDATA / redo"]
 DMA --> M["consensus_meta: term/vote/config; sync limitation"]
```

Two inter-node paths are deliberately separate. Peer data nodes and loggers are not interchangeable. Applying a consensus position is neither SQL execution nor repair of already modified pages. Native SyncRep may remain a separate PG mechanism, but this core barrier is earlier. [Paths][producer], [WAL][wal-flush], [gates][wait-fail], [metadata][meta-write].


Recovery gating depends on the WAL source: streaming waits for commit; local/archive separately permits checkpoint fetching and an invalid-synced-LSN initialization path. This is not a universal prohibition of all redo before consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init].

## Data node, logger and disabled DMA

```mermaid
flowchart TB
 MODE["DMA configuration"] --> D["DMA data node"]
 D --> W["WAL flush + consensus XLogFlush gate"]
 W --> ROLE["Leader SQL; source-specific recovery gates"]
 MODE --> LG["DMA logger node"]
 LG --> DM["Startup enters datamax: WAL retention service"]
 LG --> CL["Consensus peer or learner; transfer if log-type leader"]
 MODE --> OFF["DMA disabled"]
 OFF --> N["No DMA guarantee from these core gates"]
```

These are distinct fork roles, not three interchangeable SQL-primary candidates. Logger startup enters `polar_datamax_main`; the data-node predicate excludes logger. Mock-start, cache and force/single-node overrides further change assumptions, so the normal ACK proof does not cover them. [Predicates][node-modes], [logger startup][logger-start], [detailed boundaries](commit-barrier-analysis.md).

**Logger role:** a logger can initialize as a consensus peer or learner; the engine separately handles a log-type leader and automatic transfer. This does not make it an SQL data primary. Periodic engine stepdown also differs from immediate PG downgrade delivery: the relay has its own conditions. [Init][logger-init], [transfer][logger-transfer], [relay][pg-role-relay].

[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495

[node-modes]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13283-L13294
[logger-start]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L7896-L7904

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[logger-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L896-L936

[logger-transfer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L3067-L3082

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329
