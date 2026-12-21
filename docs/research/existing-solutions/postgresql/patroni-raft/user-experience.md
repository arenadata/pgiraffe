# Patroni: user experience

English | [Русский](user-experience.ru.md)

A stable endpoint can hide [primary discovery](#1-connections-and-routing). A failover still changes the [server session](#2-sql-and-session-state) and can make a [transaction outcome](#3-transactions-and-retry) uncertain. These are general Patroni properties with physical streaming. The built-in Raft DCS has no SQL endpoint.

## 1. Connections and routing

**Project documentation.** A load balancer can use [`/primary` or `/read-write`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L23-L35). A routing decision admits a connection; it does not migrate one. Route update and connection timeout depend on load balancer and client settings. An optional replica endpoint may serve stale reads; it does not provide generic read-your-writes when the application moves across nodes.

**Single-server comparison.** A normal PostgreSQL restart can also disconnect clients. Patroni adds candidate selection, promotion and router convergence before reconnection to a different history. With asynchronous streaming, even a successful reply can name a transaction absent from the promoted history.

**Sources:** pinned REST documentation above; [original client and mode analysis](../../patroni.md#5-four-architecture-questions); [replication modes](architecture-analysis.md#5-replication-modes-and-acknowledgements).

## 2. SQL and session state

**Mechanism and consequence.** During normal operation the server speaks stock PostgreSQL and runs SQL locally. A reconnect opens a new backend. Session settings, temporary tables, prepared statements, cursors, `LISTEN` registrations and session advisory locks remain tied to the old backend. A pool can keep its frontend socket open while replacing the PostgreSQL connection. This does not restore server-side state or an in-flight transaction. Existing direct connections to a stalled former primary may persist until it stops or is fenced.

**Sources:** [Patroni demotion and client behavior](../../patroni.md#5-four-architecture-questions), [native client retry contract](../../postgresql-synchronous-replication.md#client-retry-contract), [pooling scope of the separate etcd baseline](../../../tasks.md#2-study-the-user-journey-in-an-existing-postgresql-ha-stack).

## 3. Transactions and retry

| Client event | Consequence |
|---|---|
| Old backend exits before commit | The open transaction aborts. Reconnect and restore required session state before restarting the transaction |
| Connection drops after sending COMMIT | The client cannot infer rollback from a network error. The commit may exist on the new primary, only on the old branch, or not at all |
| Client cancels a native sync wait | PostgreSQL can already have committed locally. Subsequent reads on the old primary can see effects that failover discards |
| Strict synchronous policy cannot get an ACK | A normal synchronous write can block. Client timeouts can leave an uncertain outcome |

**Application pattern.** Give each retryable operation a stable identifier and persist the identifier and result with the effects in one database transaction. Resolve the identifier on the current primary before retrying. This gives database-local deduplication within the surviving history. It cannot certify lost history or deduplicate an external side effect. Driver error codes for these schedules remain [unmeasured here](experiments.md#3-client-and-visibility-test).

**Sources:** [original commit and cancellation analysis](../../patroni.md#3-three-decisions-about-one-commit), [native retry contract](../../postgresql-synchronous-replication.md#client-retry-contract).
