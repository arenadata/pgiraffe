# BiHA user experience

English | [Русский](user-experience.ru.md)

BiHA can hide the primary's address from new connections. It does not preserve a failed PostgreSQL session or resume a transaction. These are documented behaviors and design implications, not measured failover results.

## 1. Connect and run SQL

With `proxima`, set up a multi-host connection to the P2L ports (default `4545`). The proxy selects the leader in `LEADER_RW`. An application can use P2F (default `4547`) for read-only traffic. P2F can route to a follower with replay lag, or to a leader in `LEADER_RO`. A new P2L connection can fail or wait while no write-ready leader is available; exact errors and timing are unverified. Without the proxy, a driver or external router must select the writable node.

On one PostgreSQL server, a new transaction can see prior successful commits on that server, subject to normal snapshot rules. Splitting a write and then a read across P2L and P2F can return older data. Even `remote_apply` waits only for the required eligible standbys, not for every possible P2F target. A read-after-write contract must identify an eligible read source and the required replay position.

**Sources:** [Multi-host connection example](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-CONNECTION-PSQL-LIBPQ), [port routing and node affinity](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-LOAD-BALANCER), [replication acknowledgement modes](architecture-analysis.md#5-replication-transport-and-commit-wait).

## 2. Lose a session or transaction

`proxima` keeps a client session on the assigned node. The connection aborts if that node fails. A role change can also terminate proxy connections. Within a live connection, dynamic dedication can pin a backend for temporary tables, cursors, prepared statements, `LISTEN` and other recognized state. Extensions with private session state may require forced dedication. Dedication does not transfer session objects, locks or snapshots between machines.

A pool must discard a broken connection. The application opens a new one and reapplies required session initialization. A transaction that ended before COMMIT cannot continue with its old snapshot or locks. Start a new transaction only when it is safe to repeat its work. A SQL error confirming failure differs from a transport error that hides the result. A failover alone does not establish a fixed SQLSTATE or a safe retry point.

**Sources:** [BiHA-specific proxy limitations](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-CONSIDERATIONS-AND-LIMITATIONS-BIHA), [dynamic dedicated sessions](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-DYNAMIC-DEDICATED-SESSION), [client transition](architecture-analysis.md#2-client-operation-during-primary-change).

## 3. Resolve a lost COMMIT reply

**Proposed application behavior:** Store a unique request identifier and its result in the same transaction as the business changes. After an ambiguous reply, reconnect to the current write-ready leader and look up the identifier. Return the recorded result if present. If absent, repeat only with the same identifier and an atomic uniqueness check. A missing row on a lagging read replica proves nothing. With async loss or a discarded history, an absent identifier does not prove that the old primary never committed. Database uniqueness alone cannot protect external effects already sent from that old history.

**Sources:** [Original PostgreSQL retry contract](../../postgresql-synchronous-replication.md#client-retry-contract), [BiHA COMMIT evidence limits](../../biha.md#3-three-different-thresholds), [planned client test](experiments.md#2-proxy-and-unknown-commit-outcome).
