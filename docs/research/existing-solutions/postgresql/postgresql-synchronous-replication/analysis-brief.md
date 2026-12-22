# PostgreSQL synchronous physical replication: seven answers

English | [Русский](analysis-brief.ru.md)

Stock PostgreSQL is the native physical replication baseline. It has remote progress positions and a commit response wait. Its role changes have no built-in consensus protocol.

1. **Log boundaries.** Standbys report write, flush and replay LSNs. SyncRep uses them to release backend waits. It does not impose a cluster commit bound on WAL delivery, replay or local recovery. [Details](architecture-analysis.md#1-wal-boundaries-commit-and-recovery)
2. **Client operation.** External control selects and fences the writer. New connections can use multi-host libpq. Old sessions and transactions do not move. A lost commit reply has an unknown outcome. [Details](architecture-analysis.md#2-client-operation-during-role-change)
3. **Initial state.** Take a consistent physical base backup. Keep the required WAL through backup and startup. Replay it and catch up on the selected timeline. [Details](architecture-analysis.md#3-initial-state-and-catch-up)
4. **Live changes.** Standbys can join or leave online. A configuration reload changes acknowledgement rules. There are no votes or joint transitions. [Details](architecture-analysis.md#4-live-changes-and-promotion)
5. **Replication modes.** Native physical streaming carries the same WAL in asynchronous and synchronous modes. The transaction setting selects no remote wait, a remote write, a remote flush, or remote replay. [Details](architecture-analysis.md#5-replication-and-wait-modes)
6. **Log unit.** PostgreSQL produces physical WAL records. The network carries bounded byte ranges, independent of record and transaction boundaries. The standby startup process performs redo. There is no separate consensus log for data or control. [Details](architecture-analysis.md#6-log-unit-production-and-apply)
7. **Adoption.** Initialize or keep the primary. Seed two physical standbys online. Enable synchronous waits after catch-up. Keep the application SQL and check the order on each standby after replay. [Details](adoption.md)
