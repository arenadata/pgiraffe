# User experience

English | [Русский](user-experience.ru.md)

**Purpose.** Examine how applications and end users interact with dirac/pg-raft, from connecting and executing SQL to failover behavior and resuming work.

**Scope.** Drivers and connection endpoints, transactions and session state, errors and reconnection, unknown COMMIT outcomes and safe retries. For each scenario, record application actions, automatic system actions, the outcome, limitations and supporting sources.

**Assessment for PGiraffe.** How closely the cluster behaves like a single PostgreSQL instance: compatibility, predictability and the additional knowledge and application logic required. Identify advantages and disadvantages against our [product principles, §1](../../../../project-principles.md).

**Finding.** The proxy gives new connections one PostgreSQL endpoint. A primary change still ends the old session. The application must reconnect and resolve any uncertain transaction before retrying.

## 1. Connect and resume

| Scenario | Direct connection to one PostgreSQL server | Dirac main port |
| --- | --- | --- |
| Normal operation | The driver connects to the server and executes SQL there. | The proxy chooses the sole serving primary and relays the PostgreSQL protocol. PostgreSQL still executes SQL. |
| No primary ready | A stopped server cannot accept a new SQL session. | The proxy can accept TCP and hold startup traffic for up to 30 s by default. A driver can time out first. |
| Role change during a session | No comparable role change on a single server. A server restart still requires reconnection. | A primary switch closes the old connection. An open transaction cannot resume, and the application must restore session state on the new connection. |

**Verified implementation:** [routing, waits and connections](architecture-analysis.md#client-failover). A connection to a proxy node port selects a fixed node and does not provide primary routing. [PostgreSQL 18 libpq documentation](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-PQRESET) specifies that `PQreset` opens a new connection. It does not resume a session.

**Prior measurement:** the [libpq handover probe](experiments/lifecycle/README.md#libpq-observation) found `CONNECTION_BAD` and no server SQLSTATE. The acknowledged row survived. The row from a transaction that never sent COMMIT was absent. The new connection had no old custom GUC, temporary table or prepared statement. This covers one controlled handover with hooks, `fsync` wait and both ledger sync flags enabled.

## 2. Resolve a lost COMMIT reply before retry

A connection failure after sending COMMIT leaves its outcome unknown on single PostgreSQL as well as through Dirac. Dirac forwards SQL protocol bytes and has no request ID or result journal. A new connection can restore access, but its success says nothing about the previous transaction. The [four wait modes](commit-barrier-analysis.md#four-modes) also differ in what a received success reply proves.

**Application design option.** Give the business operation a stable request ID. Store that ID, the database change and its result in the same transaction. On reconnect to the serving primary, look up the result or retry under the same unique key. For example, [PostgreSQL `INSERT ... ON CONFLICT`](https://www.postgresql.org/docs/18/sql-insert.html#SQL-ON-CONFLICT) can reserve the key before applying the change. Verify that a repeated key represents the same operation. This protects that database change under the tested durability and history assumptions. External side effects require their own duplicate protection.

The open-transaction probe did not drop a COMMIT reply. The [planned lost-reply check](experiments.md#planned-client-check-lost-commit-reply) tests that gap. See also [administrator diagnostics](admin-experience.md#2-distinguish-proxy-health-from-sql-service).
