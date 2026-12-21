# pg_auto_failover: user experience

English | [Русский](user-experience.ru.md)

The client uses ordinary PostgreSQL SQL and wire protocol. [Host selection](#1-connection-and-failover) can find a new writer. The application still handles [session reset, transaction failure and uncertain COMMIT](#2-sql-sessions-and-unknown-outcomes).

## 1. Connection and failover

The documented multi-host libpq DSN uses `target_session_attrs=read-write`, for example `postgresql://a,b,c/app?target_session_attrs=read-write`. On connection, libpq tries the configured hosts and accepts a session that permits read-write transactions by default. This filter rejects a hot standby or a server with `default_transaction_read_only=on`. A newly promoted server can still be in the latter state during the [role transition](architecture-analysis.md#2-client-failover).

An application uses the same DSN to reconnect, provided it still lists reachable, eligible hosts. A pool can do this for a new backend connection. The DSN does not subscribe to monitor decisions or redirect an already connected client. It also cannot prove that a reachable server with read-write defaults remains the authorized writer. Losing the monitor can delay recovery after losing the primary, even when standbys have WAL.

**Sources:** [Project multi-host connection documentation](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/architecture.rst#L175-L205), [PostgreSQL 18 libpq session selection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/libpq.sgml#L2342-L2351), [monitor failure behavior](../../pg-auto-failover.md#2-authority-and-fencing).

## 2. SQL, sessions and unknown outcomes

| Scenario | Application effect |
| --- | --- |
| Normal connection | SQL, transactions and session features are native. Remote ACK policy can add wait time or block a synchronous COMMIT while eligible standbys are unavailable. |
| Existing connection during failover | The socket stays attached to its original backend until it closes or fails. A new connection has fresh session state. Restore session settings as applicable. Recreate prepared statements, temporary tables and cursors. Reissue `LISTEN` and reacquire session locks if needed. |
| Open transaction | The old backend aborts unfinished work on exit. The new connection cannot resume the transaction. If a failure happens during COMMIT, do not infer abort from disconnection. |
| Lost COMMIT reply | The new primary can contain the committed effect even if the client did not receive success. Durability also depends on the [effective wait and surviving history](architecture-analysis.md#5-replication-modes-and-acknowledgements). |
| Retried write | For a business action that must not run twice, persist an application operation key and result atomically with the effect. After reconnect, check the operation key on the active writer before deciding whether to retry. The baseline does not replay or deduplicate arbitrary SQL for the application. External effects need their own contract. |

A direct connection to one PostgreSQL server also loses its session on disconnection and can have an uncertain COMMIT reply. The cluster adds endpoint selection, a no-writer interval, and the possibility that a newly chosen history lacks commits allowed by a weaker policy. There are no measured disconnect codes, failover delays, or retry results for this pin in this dossier. See the [client experiment](experiments.md#1-client-cutover-and-lost-commit-reply).

**Sources:** [Original failover and session analysis](../../pg-auto-failover.md#5-four-architecture-questions), [native PostgreSQL client retry contract](../../postgresql-synchronous-replication.md#client-retry-contract).
