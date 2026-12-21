# Masahiko Sawada's pg_raft: user experience

English | [Русский](user-experience.ru.md)

[Dossier](README.md) · [Administration](admin-experience.md) · [Client architecture](architecture-analysis.md#2-client-operation-after-a-primary-change)

The prototype does not present one logical PostgreSQL server. Applications connect to a specific PostgreSQL instance and use its [local SQL state](#1-normal-sql-and-worker-elections). The extension does not handle [session recovery or ambiguous outcomes](#2-connection-loss-and-unknown-commit).

## 1. Normal SQL and worker elections

The [worker role switch](architecture-overview.md#2-state-and-boundaries) does not promote or fence a PostgreSQL process. A worker losing leadership does not itself close an application connection or roll back an open transaction. An application can infer neither that the worker's leader owns all writes nor that a follower rejects writes. These are source conclusions about the role switch, not observed client behavior.

The extension's [`propose_message` result](architecture-analysis.md#6-log-unit-producer-and-apply) is a separate SQL API. `true` after a completed queue call does not prove that the message has a local committed row or a durable copy on another node. It gives no durability guarantee for an application transaction.

**Sources:** Role switch, proposal API and [original client analysis](../../masahiko-sawada-pg-raft.md#6-four-architecture-questions).

## 2. Connection loss and unknown COMMIT

An external PostgreSQL failover may close the client's connection. A new connection has new session state. The client must select a reachable, writable endpoint and restore required settings and prepared statements. An open transaction cannot resume on the replacement connection; temporary tables, cursors and session locks do not transfer. The extension supplies no driver-specific error or failover contract.

Treat a lost reply after sending COMMIT as unknown. A connection error alone does not establish that the transaction aborted or survived a subsequent failover. For an application retry contract, use a unique operation ID and record its result in the same transaction as the change. Check the ID on the authoritative history before retrying. This is a pgiraffe design requirement, not an extension feature. It requires a separate guarantee that the selected history includes the committed operation.

**Sources:** [PostgreSQL baseline client retry contract](../../postgresql-synchronous-replication.md#client-retry-contract); [pgiraffe user priorities](../../../../project-principles.md#1-highest-priority-the-end-user-experience).
