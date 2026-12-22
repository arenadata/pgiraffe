# pg_auto_failover: brief answers

English | [Русский](analysis-brief.ru.md)

Answers to the seven [shared questions](../analysis-questions.md) for a centralized HA baseline with native PostgreSQL physical replication.

1. **Log alignment.** No Raft head, commit index or apply index exists. PostgreSQL has local and standby WAL positions. Native `SyncRep` can wait at `COMMIT`; the monitor uses reported positions for role changes. PostgreSQL replay has no monitor commit barrier. [Details](architecture-analysis.md#1-wal-and-progress-boundaries)
2. **Client failover.** The monitor and keepers change roles. Multi-host libpq selects a read-write endpoint on connection. The client or pool reconnects and restores session setup. A lost COMMIT reply stays uncertain. [Details](architecture-analysis.md#2-client-failover)
3. **Initial state.** The keeper creates a physical base backup via PostgreSQL, then starts recovery. A slot can retain needed WAL. The secondary state has health, timeline and lag checks. [Details](architecture-analysis.md#3-initial-state-and-catch-up)
4. **Membership.** Add and drop change the monitor's registry and can change the synchronous ACK policy. The keeper's completed local action is separate from the assigned state. A forced removal does not fence the removed host. Data nodes do not vote. [Details](architecture-analysis.md#4-live-membership)
5. **Replication modes.** Native physical streaming carries WAL in synchronous and asynchronous modes. A positive standby count uses an `ANY N` policy. A zero count can still wait for a standby or permit primary-only commits. Logical decoding for external CDC is separate. [Details](architecture-analysis.md#5-replication-modes-and-acknowledgements)
6. **Exact unit.** PostgreSQL sends physical WAL byte ranges. PostgreSQL creates and replays WAL. The monitor stores node reports, goals, events and lineage metadata. None of those rows is a Raft entry or a verdict on a SQL transaction. [Details](architecture-analysis.md#6-log-unit-producer-and-apply)
7. **Adoption.** Register a new or populated primary first. Seed two standbys and check the same warehouse order on both. Change client routing, keep the SQL and reconcile uncertain commits. [Details](adoption.md)
