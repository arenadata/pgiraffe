# pg_auto_failover: architecture overview

English | [Русский](architecture-overview.ru.md)

One group contains a data primary, its standbys, and a separate control authority. The [monitor loop](#1-components-and-paths), [write path](#2-write-and-transition) and [client connection path](user-experience.md#1-connection-and-failover) can progress or fail independently.

## 1. Components and paths

```mermaid
flowchart LR
    C["Client / libpq"] -->|SQL| A["PostgreSQL primary A"]
    C -.->|try another host on reconnect| B["PostgreSQL standby B"]
    A ==>|physical WAL| B
    A ==>|physical WAL| D["PostgreSQL standby C"]
    B -->|write / flush / replay feedback| A
    D -->|write / flush / replay feedback| A
    K["Keeper on each data host"] <-->|reports and goals| M["Separate PostgreSQL monitor"]
    K -.->|local control| A
    K -.->|local control| B
    K -.->|local control| D
```

The keeper box represents three processes, one for each data node. The monitor also checks node health. The dashed client line is a connection attempt: the ordinary write client accepts B only after it becomes read-write by default. A monitor failure can prevent decisions while existing WAL streaming continues.

**Sources:** [Monitor behavior and health](../../pg-auto-failover.md#2-authority-and-fencing), [client selection](../../pg-auto-failover.md#5-four-architecture-questions), [physical streaming feedback](../../postgresql-synchronous-replication.md#2-which-copy-is-durable).

## 2. Write and transition

1. A executes SQL, generates WAL, and streams WAL to B and C. Its [commit policy](architecture-analysis.md#5-replication-modes-and-acknowledgements) selects which progress counts for a waiting backend. Standby redo runs separately.
2. On failure, the monitor uses reports and health to coordinate candidate selection. Catch-up can temporarily use another standby as the upstream. The keeper promotes the candidate and can hold ordinary read-write client admission during the transition.
3. After cutover, the prior primary may require rewind or reseeding. The new primary's WAL timeline and the control goal describe different parts of the transition.

**Sources:** [Candidate selection](../../pg-auto-failover.md#3-replication-and-candidate-selection), [promotion and repair](../../pg-auto-failover.md#4-promotion-rejoin-and-failure-test), [detailed progress boundaries](architecture-analysis.md#1-wal-and-progress-boundaries).
