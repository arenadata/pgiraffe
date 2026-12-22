# pgElephant/pgraft: Seven answers

English | [Русский](analysis-brief.ru.md)

[Dossier](README.md) · [Shared questions](../analysis-questions.md) · [Full analysis](architecture-analysis.md#six-question-recheck)

1. **WAL and Raft boundaries.** The log head and commit index count extension entries. Go apply progress can precede C effect completion. No Raft index controls PostgreSQL WAL flush, replay, or SQL COMMIT. [Detail](architecture-analysis.md#1-raft-log-and-postgresql-wal)
2. **Leadership change.** A client queries the extension leader and selects its SQL endpoint. No session or transaction moves. At `bc816afe`, a successful put can mean only queue acceptance. At `835bf392`, a timeout can return `NULL` even when the write subsequently takes effect. [Detail](architecture-analysis.md#2-client-operation-during-leadership-change)
3. **Initial state.** Operators provision PostgreSQL. Raft sends a retained log tail or a snapshot and tail for the extension. The `bc816afe` snapshot lacks KV contents; `835bf392` includes them. Neither establishes a physical bootstrap LSN. [Detail](architecture-analysis.md#3-initial-state-and-catch-up)
4. **Membership.** Add and remove use serialized Raft changes. The old majority commits the change; the new voter set takes effect on apply. There is no learner catch-up gate in the reviewed SQL add path. Restart after a committed change remains a test obligation. [Detail](architecture-analysis.md#4-live-membership)
5. **Replication modes.** pgraft replicates extension state using its own peer transport. Native PostgreSQL physical or logical replication and synchronous commit waits are not part of this path. [Detail](architecture-analysis.md#5-replication-modes)
6. **Log unit.** One normal entry on the KV API path carries one JSON put or delete operation. The C worker produces the bytes and applies the committed effect to the local KV store. Membership entries update the Raft configuration. [Detail](architecture-analysis.md#6-log-unit-producer-and-consumer)
7. **Adoption.** Fresh and populated servers can host a KV group. Neither path replicates warehouse orders. Keep the original SQL writer. [Detail](adoption.md)
