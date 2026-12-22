# ShardPG / pg_partdist: архитектура компонентов

[English](architecture-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

```mermaid
flowchart TB
 C["SQL client / Citus"] --> PG["Patched PostgreSQL: native SQL + shard MVCC"]
 PG --> CAP["pg_partdist: WAL capture / ParWAL"]
 CAP --> R["pg_raft: RDL with physical payload + group consensus"]
 PG -->|"Control API proposals"| R
 R -->|"ParWAL quorum result to transaction callback"| PG
 R <-->|"SQL/libpq RPC: descriptors + ParWAL hex payload"| PEER["Peer PG: pg_raft + RDL / ParWAL"]
 R --> CP["Control SQL apply; cursor after PG COMMIT + flush"]
 PEER --> RP["pg_partdist replay: pages + shard status + checkpoint"]
 T["TSO / transaction decisions"] --> PG
 T --> RP
 B["Maintenance FULL/FPI/CLOG/MVCC/END baseline"] --> RP
```

Контейнеры обозначают ответственность, а не отдельный процесс на каждый box. На каждой ноде есть capture и replay; лидерство относится к группе. ACK RDL/physical prefix не равен replay, SQL projection или видимости. PREPARE/verdict и baseline — дополнительные пути, раскрытые в [разборе барьеров](commit-barrier-analysis.ru.md). [Build][build], [wiring][hook], [ACK][follower], [baseline][baseline].


## Обычный commit и подготовленная транзакция

```mermaid
flowchart LR
 SQL["SQL modifies local managed relations"] --> PC["PRE_COMMIT callback"]
 PC --> LD["Local ParWAL DATA flush"]
 LD --> DQ["DATA quorum"]
 DQ --> CM["COMMIT marker + quorum"]
 SQL --> PP["PRE_PREPARE callback: registered batch"]
 PP --> PD["Local DATA drain: no separate quorum"]
 PD --> PM["Append PREPARE pair"]
 PM --> PQ["Complete DATA + PREPARE prefix quorum"]
 PQ --> GX["Native prepared participant"]
 GX --> V["Canonical verdict replicated per shard"]
 CM --> VS["Shard terminal status / visibility"]
 V --> VS
```

Диаграмма показывает только managed data-group path. Control SQL projection имеет свой post-COMMIT callback; vanilla local XID и shard XID не тождественны. При quorum error нет перехода к terminal visibility по этой успешной ветви, но возможные physical effects требуют repair. [Callbacks][capture-path], [verdict][verdict-path], [разбор](commit-barrier-analysis.ru.md).

Legacy PREPARE может выполнять отдельные replication rounds; на схеме показан registered batch. Native COMMIT record не равен ParWAL COMMIT marker. [Wrapper][prepare-wrapper], [prefix][prepare-prefix].

[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/Makefile#L1-L76
[follower]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20580
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255


[capture-path]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L173-L241
[verdict-path]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx_pending.c#L1332-L1385

[prepare-wrapper]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L167-L188

[prepare-prefix]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/dtx/dtx_participant.c#L335-L382
