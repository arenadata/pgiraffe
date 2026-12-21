# PostgreSQL synchronous physical replication: architecture at a glance

English | [Русский](architecture-overview.ru.md)

The primary ships physical WAL bytes to each direct standby. Standbys report write, flush and replay progress. The primary can use those reports to release waits. External control must select and fence the writer.

```mermaid
flowchart LR
    Client["SQL client"] --> Backend["A: SQL backend"]
    Backend ==>|WAL records| WAL["A: WAL buffers and files"]
    WAL ==>|byte ranges| Sender["A: WAL sender"]
    Sender ==>|physical stream| Receiver["B or C: WAL receiver"]
    Receiver ==>|write and flush| Remote["B or C: WAL files"]
    Remote ==>|records| Redo["B or C: startup and redo"]
    Redo -->|replay position| Receiver
    Receiver -->|write, flush, replay| Sender
    Sender -->|SyncRep progress| Backend
    Control["Operator or HA manager"] -. fence or promote .-> Backend
    Control -. fence or promote .-> Redo
```

The diagram shows one standby path; B and C run separate receivers and startup processes. A WAL sender's progress report does not authorize either standby to become the primary.

## 1. Data, wait and control

- **Data:** [WAL records and byte ranges](architecture-analysis.md#6-log-unit-production-and-apply) explain what moves and what redo applies. The [bootstrap path](architecture-analysis.md#3-initial-state-and-catch-up) supplies the initial data files.
- **Wait:** [write, flush and replay](architecture-analysis.md#5-replication-and-wait-modes) are separate conditions. [Publication and recovery paths](architecture-analysis.md#1-wal-boundaries-commit-and-recovery) operate outside this wait.
- **Control:** [external fencing and promotion](architecture-analysis.md#4-live-changes-and-promotion) choose the next primary. [Client reconnection](architecture-analysis.md#2-client-operation-during-role-change) remains separate.

**Sources:** [PostgreSQL standby documentation](https://www.postgresql.org/docs/18/warm-standby.html), [physical streaming protocol](https://www.postgresql.org/docs/18/protocol-replication.html) and the [pinned source analysis](architecture-analysis.md).
