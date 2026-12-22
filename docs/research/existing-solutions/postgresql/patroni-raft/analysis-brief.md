# Patroni: seven short answers

English | [Русский](analysis-brief.ru.md)

Answers to the [seven research questions](../analysis-questions.md) for the [pinned scope](project-overview.md#1-scope-and-source).

## 1. How do the log boundaries align?

They are independent. PySyncObj receives, commits and applies DCS commands. PostgreSQL writes, flushes and replays WAL. Native synchronous wait may delay COMMIT; no Raft index gates WAL or SQL visibility. PostgreSQL timeline repair removes effects of a discarded branch from the former primary.

Details: [log boundaries](architecture-analysis.md#1-raft-log-and-postgresql-wal).

## 2. What happens when the primary changes?

Patroni promotes an eligible candidate with the DCS lock. A client or load balancer finds the new primary. Existing sockets, session state and open transactions do not move. A lost COMMIT reply can leave an unknown outcome.

Details: [user experience](user-experience.md).

## 3. How does a new node catch up?

PySyncObj restores or transfers DCS state independently. A PostgreSQL replica uses a physical backup or configured restore and needs WAL for recovery and continued streaming. A control snapshot cannot restore a database.

Details: [initial state](architecture-analysis.md#3-bootstrap-catch-up-and-rejoin).

## 4. Can membership change online?

The adapter exposes live DCS add and remove operations. The exact reviewed library floor changes its voter set before commit; a safe transition across faults is unproven. Standby readiness and `/sync` policy follow a separate transition process.

Details: [membership and interruption](architecture-analysis.md#4-live-membership).

## 5. Who transfers data?

Stock PostgreSQL transfers physical WAL in asynchronous, priority synchronous and quorum synchronous configurations. SyncRep provides the optional wait. PySyncObj TCP replicates the control log only.

Details: [mode-specific paths and ACKs](architecture-analysis.md#5-replication-modes-and-acknowledgements).

## 6. What is one Raft entry?

An application entry is a typed serialized command at an index and term. A command invokes a control method such as setting one key or deleting a key prefix. Apply changes the map. No entry represents an SQL statement, a transaction or a WAL record.

Details: [entry format and producer/apply path](architecture-analysis.md#6-exact-log-unit-and-application).

## 7. How do users adopt and verify replication?

Patroni can initialize a primary or take control of a running PostgreSQL instance in place. It copies the database to a standby. Keep the order transaction. Verify the order and stock on the standby after WAL replay. A Raft vote cannot verify either value.

Details: [setup, migration and client recovery](adoption.md).
