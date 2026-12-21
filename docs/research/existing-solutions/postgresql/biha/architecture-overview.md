# BiHA architecture overview

English | [Русский](architecture-overview.ru.md)

Three full data nodes in one segment. The diagram shows one follower; the second has the same direct link. It shows responsibilities, not the vendor's internal process calls.

```mermaid
flowchart LR
    app["Application or pool"] --> proxy["Optional proxima"]
    proxy --> pgA["Leader PostgreSQL: SQL, WAL, SyncRep"]
    pgA ==>|Physical WAL bytes| pgB["Follower PostgreSQL: receive, flush, redo"]
    pgB -->|Write, flush, replay positions| pgA
    bihaA["Leader BiHA worker"] <-.->|Control channel| bihaB["Follower BiHA worker"]
    bihaA -.->|Control of local role and replication| pgA
    bihaB -.->|Control of local role and replication| pgB
    bihaA -.->|Role and readiness events| proxy
```

## 1. Component boundaries

- **Control:** BiHA exchanges heartbeats, manages role changes and adjusts PostgreSQL settings. Election quorum (`nquorum`) and write admission (`minnodes`) are distinct. See [WAL and consensus boundaries](architecture-analysis.md#1-wal-and-consensus-boundaries) and [live membership](architecture-analysis.md#4-live-membership).
- **Data:** PostgreSQL produces, streams and replays WAL. The standby reports positions. A synchronous wait can use those positions before normal COMMIT completion. See [transport and waits](architecture-analysis.md#5-replication-transport-and-commit-wait) and [log unit](architecture-analysis.md#6-log-unit-producer-and-apply).
- **Client:** `proxima` takes topology and events from BiHA. It routes new connections; existing connections stay tied to a node. See [client failure behavior](user-experience.md).
- **Lifecycle:** `bihactl` prepares the instance and copies the first physical backup. The worker manages ongoing roles. See [bootstrap](architecture-analysis.md#3-initial-state-and-catch-up) and [repair procedures](admin-experience.md#3-diagnose-and-recover).

**Sources:** [Original study: extension and core](../../biha.md#2-extension-and-core), [vendor component logging](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-LOGGING), [proxima integration](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-CONSIDERATIONS-AND-LIMITATIONS-BIHA).
