# PolarDB X-Paxos: user experience

English | [Русский](user-experience.ru.md)

The public fork provides a PostgreSQL SQL endpoint on the primary. [Connections](#1-normal-operation) can use standard libpq. [Failover](#2-primary-replacement) interrupts server sessions. An application must handle [uncertain commit outcomes](#3-lost-commit-reply).

## 1. Normal operation

Applications send SQL and use PostgreSQL transactions. The normal synchronous write path waits before local commit-status publication. Other sessions still need an applicable snapshot to see the result. A healthy cluster can appear as one PostgreSQL server if the client always reaches the writable endpoint. The checked driver selects a host at connection time; no stable endpoint managed by this standalone path was established.

**Sources:** [Commit and visibility](../../polardb.md#3-sql-visibility-and-page-writes), [libpq selection](../../polardb.md#9-four-architecture-questions).

## 2. Primary replacement

| Scenario | Single PostgreSQL expectation | X-Paxos deployment and client action |
| --- | --- | --- |
| Open a connection | Use the configured endpoint. | Use a known host list and `target_session_attrs=read-write`, or an external endpoint that tracks the writable node. The probe tests the session's read-only status at connection time. It does not prove future authority. |
| Existing connection during failure | A server restart can close the socket. | Demotion can kill old backends even if those hosts remain reachable. Reconnect and wait for SQL readiness on the replacement. A pool can replace a connection. |
| Session state | State survives while its backend lives. | Restore reproducible settings and prepared statements. Temporary tables, cursors, `LISTEN` registrations and session advisory locks are tied to the old backend. A pool cannot restore them merely by opening a connection. |
| Open transaction | Work in progress belongs to the backend. | The transaction does not migrate. Retry it as a new transaction only when failure or a stored outcome permits it. |
| Fresh read during partition | A live server can serve its current view. | No checked fresh-read authority contract excludes a stale successful read on the former primary before demotion. |

The session-state consequences follow from the backend loss and PostgreSQL's session model. No driver-specific error codes, interruption duration or connection-pool behavior were measured.

**Sources:** [Election and demotion](../../polardb.md#4-election-and-leadership-change), [libpq and session behavior](../../polardb.md#9-four-architecture-questions), [open read-authority question](../../polardb.md#open-questions).

## 3. Lost COMMIT reply

If the connection drops after the application sends COMMIT, it must treat the outcome as unknown. A failed DMA wait can exit without a normal abort. A successful commit can also lose its reply. The checked design has no transaction outcome service or transparent retry for SQL requests.

For retryable business operations, use a unique operation identifier and store it with the result in the same transaction. Reconnect to the accepted writable endpoint and query that identifier before retrying. Make the identifier unique in the database so duplicate submissions cannot both apply the operation. This is an application strategy. It assumes the selected endpoint exposes the authoritative and published history.

**Sources:** [Original failure analysis](../../polardb.md#9-four-architecture-questions), [PostgreSQL baseline retry contract](../../postgresql-synchronous-replication.md#client-retry-contract), [pgiraffe user goal](../../../../project-principles.md#1-highest-priority-the-end-user-experience).
