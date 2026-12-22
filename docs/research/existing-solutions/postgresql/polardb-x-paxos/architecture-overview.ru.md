# PolarDB X-Paxos: архитектура компонентов

[English](architecture-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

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

Два межузловых пути намеренно показаны раздельно. Peer data node и logger неравнозначны. Consensus apply позиции не означает SQL execution или исправление уже изменённых страниц. Native SyncRep может оставаться отдельным PG механизмом, но здесь core barrier расположен раньше него. [Paths][producer], [WAL][wal-flush], [gates][wait-fail], [metadata][meta-write].


Recovery gate зависит от источника WAL: streaming ждёт commit; local/archive отдельно допускает checkpoint fetch и путь с ещё невалидным synced LSN. Это не универсальный запрет любого redo до consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init].

## Data node, logger и выключенный DMA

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

Это разные роли fork, а не три взаимозаменяемых кандидата SQL primary. Logger уходит в `polar_datamax_main`; data-node predicate исключает logger. Mock-start, cache и force/single-node overrides дополнительно меняют предпосылки, поэтому обычный ACK proof на них не переносится. [Predicates][node-modes], [startup logger][logger-start], [подробные ограничения](commit-barrier-analysis.ru.md).

**Logger role:** logger может инициализироваться как consensus peer или learner; engine отдельно обрабатывает log-type leader и его auto-transfer. Это не готовность обслуживать SQL как data primary. Одновременно periodic engine stepdown не равен немедленной доставке downgrade в PG: relay имеет собственные условия. [Init][logger-init], [transfer][logger-transfer], [relay][pg-role-relay].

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
