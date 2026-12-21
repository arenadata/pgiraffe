# pgElephant/pgraft: Architecture overview

English | [Русский](architecture-overview.ru.md)

[Dossier](README.md) · [Six answers](analysis-brief.md) · [Detailed analysis](architecture-analysis.md#six-question-recheck)

## 1. Process layout

```mermaid
flowchart LR
    Client["SQL client"] --> Backend["PostgreSQL backend"]
    Backend --> Commands["Extension command queue"]
    Commands --> Worker["C background worker"]
    Worker --> Go["Go library: etcd Raft"]
    Go --> Store["Local Raft storage"]
    Go <-->|Raft messages| Peer["Peer Go library"]
    Go --> Committed["Committed entry queue"]
    Committed --> Worker
    Worker --> KV["Local KV state and image"]
    Backend --> PG["Application tables and native WAL"]
```

The [Go library and worker](../../pgelephant-pgraft.md#1-deployment-and-authority) run on each PostgreSQL server. The diagram shows one node and one peer. The [command producer](architecture-analysis.md#6-log-unit-producer-and-consumer) serializes extension calls. The [replication path](architecture-analysis.md#5-replication-modes) transfers Raft messages. Native WAL stays outside that path.

## 2. Three progress points

1. **Local log head:** the Raft store accepts entries, including entries without a majority.
2. **Commit index:** etcd Raft exposes the committed prefix through Ready. The adapter persists Ready before sending its messages.
3. **Apply:** Go hands off the committed entry. The C effect and the SQL function result follow separately.

The [commit analysis](architecture-analysis.md#1-raft-log-and-postgresql-wal) identifies the differences between pins. The [initial-state analysis](architecture-analysis.md#3-initial-state-and-catch-up) traces snapshot contents, installation, and retained entries.
