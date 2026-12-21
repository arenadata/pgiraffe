# Neon Safekeepers: user experience

English | [Русский](user-experience.ru.md)

Hosted Neon provides a stable PostgreSQL endpoint. Compute replacement can still interrupt a session, stop an open transaction, or hide the result of `COMMIT`. The [single-server goal](../../../../project-principles.md#1-highest-priority-the-end-user-experience) requires clear behavior for each case.

## 1. Connection and failover

**Vendor documentation.** The [proxy routes new PostgreSQL connections by endpoint ID](https://neon.com/docs/connect/connection-errors#the-endpoint-id-is-not-specified). The [hosted service restarts or reschedules compute](https://neon.com/docs/introduction/high-availability#compute-failover). A client keeps its connection string and reconnects after an interruption. This avoids application-side leader discovery. The local demo connects directly to compute and does not establish hosted routing or recovery times.

| Scenario | Application effect |
| --- | --- |
| Active SQL call loses its connection | The client sees a connection failure or timeout. Renew the connection through the endpoint. The exact driver error depends on when the connection fails. |
| Open transaction loses its backend | It cannot continue on the replacement. Restart the transaction if the outcome is known or the operation can be safely repeated. |
| Session state after failover | Re-create needed temporary objects and prepared statements. Reapply session settings as needed; a reconnect starts a new session. |
| Read-only compute | An asynchronous replica can lag. Use the authoritative write endpoint for outcome checks that require current data. |

**Sources:** [Hosted compute failover](https://neon.com/docs/introduction/high-availability#compute-failover), [session data](https://neon.com/docs/introduction/high-availability#impact-on-session-data-after-failover), and [read replica architecture](https://neon.com/docs/introduction/read-replicas#read-replica-architecture).

## 2. Uncertain commit outcome

The [quorum barrier](architecture-analysis.md#1-wal-head-commit-and-apply) determines durable WAL. A connection can fail after that barrier but before the client receives `COMMIT` success. Disconnection does not tell the client whether the transaction committed. This ambiguity also exists if a single PostgreSQL server crashes during the reply.

**Application design proposal.** Put a unique request ID, the database effects, and the saved result in the same transaction. On reconnect, look up the request ID on the authoritative endpoint. Retry with the same ID under a uniqueness constraint so concurrent attempts do not duplicate the effects. This does not cover external side effects unless the application also makes their delivery repeatable.

**Limit.** Quorum feedback does not certify fresh snapshots on an isolated old compute. The pinned source does not establish cancellation behavior for hosted settings or automatic replay of arbitrary SQL by the proxy.

**Sources:** [Native client retry contract](../../postgresql-synchronous-replication.md#client-retry-contract), [fork wait limits](../../neon.md#8-extension-or-core), and [planned client check](experiments.md#3-quorum-durability-and-lost-commit-reply).
