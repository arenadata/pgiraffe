# PostgreSQL synchronous physical replication: user experience

English | [Русский](user-experience.ru.md)

A connection to the current primary uses the normal PostgreSQL SQL protocol. Failover changes which server accepts writes. It does not extend an existing connection, transaction or session to the new primary.

## 1. Normal connection and SQL

Use a writer endpoint maintained by an operator or HA manager, or supply multiple hosts and `target_session_attrs=read-write` to libpq. This setting acts on new connections. The server role check cannot distinguish two writable primaries.

Run SQL and transactions as on one PostgreSQL server. The [commit mode](architecture-analysis.md#5-replication-and-wait-modes) can extend commit latency. If the required standbys are absent, a late wait can leave the client waiting after the primary commits locally. A fresh query on a different standby can lag, even after `remote_apply` completes on one standby. Use the authoritative writer for fresh reads that need the outcome.

## 2. Failure and session state

When a primary connection fails, reconnect to the new writer and restore settings and prepared statements. Temporary tables, cursors, `LISTEN` registrations and session advisory locks belong to the old session. An open transaction cannot resume. PostgreSQL rolls back a transaction still open at backend exit. A connection already on the standby can survive promotion; this is the same backend, not a transfer.

## 3. Lost commit reply

Treat a disconnect or timeout after sending `COMMIT` or an autocommit write as unresolved. A query cancellation during `SyncRep` may return success with a warning that remote replication is unconfirmed. Keep the error, warning and command status separate.

On the fenced, authoritative history, use a unique request ID and store the result with the database write in the same transaction. On retry, claim the same ID or return its recorded result; reject a changed payload. The [original contract](../../postgresql-synchronous-replication.md#client-retry-contract) defines the claims, retry window and external-effect limits. Neither reconnection nor this pattern can recover a lost database history.

**Sources:** [Client trace and code references](../../postgresql-synchronous-replication.md#5-four-architecture-questions), [libpq connection controls](https://www.postgresql.org/docs/18/libpq-connect.html), [protocol termination](https://www.postgresql.org/docs/18/protocol-flow.html#PROTOCOL-FLOW-TERMINATION), [prior observations](experiments.md#1-prior-executed-checks).
