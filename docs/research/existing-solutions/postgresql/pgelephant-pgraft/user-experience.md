# pgElephant/pgraft: User experience

English | [Русский](user-experience.ru.md)

[Dossier](README.md) · [Client mechanism](architecture-analysis.md#2-client-operation-during-leadership-change) · [Administration](admin-experience.md)

The extension does not make several PostgreSQL servers behave like one SQL server. It gives clients a leader for the KV API. Clients or their routing layer select the endpoint.

## 1. Connection and reads

The client uses a normal PostgreSQL connection. `pgraft.get_leader()` returns an ID the client must map to a SQL endpoint. `pgraft.is_leader()` checks the current node's reported role. These are [status functions](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L219-L239). They do not redirect a connection. KV reads use the state of the connected server; a follower can return an older value. No fresh-read quorum barrier was established. See the [original read trace](../../pgelephant-pgraft.md#2-what-a-successful-write-means).

## 2. Sessions, SQL and transactions

After an extension election, an open connection to a surviving PostgreSQL server can stay open. It stays bound to that server. A new leader-only KV write can need a different connection. If PostgreSQL fails, the client must reconnect and rebuild session state. Prepared statements, temporary tables, cursors, and open transactions do not move.

Native SQL and DDL are outside this consensus group. KV writes run in an independent worker. **Inference:** ordinary SQL `ROLLBACK` cannot undo a separately applied KV operation. The KV call and a table update do not have a demonstrated atomic commit. See [producer and apply](architecture-analysis.md#6-log-unit-producer-and-consumer) and [the planned check](experiments.md#5-client-failover-and-uncertain-writes).

## 3. Unknown results and safe retries

At `bc816afe`, [`kv_put` returns `true` for a zero result](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv_sql.c#L119-L125). The [put helper returns the command queue result](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv.c#L48-L59), so `true` can precede Raft commitment and the local C effect.

At `835bf392`, `kv_put` [waits for the local C effect](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L50-L93). It maps applied to `true`, known failure to `false`, and its ten-second timeout to `NULL`. Leadership rejection and a full queue can raise SQL `ERROR`. The wait checks PostgreSQL interrupts; a client cancellation can stop waiting after submission. The [result mapping](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L158-L167) cannot prove rollback after a timeout.

Use the call ID from the warning to inspect `pgraft.command_status` where the status is available. If the connection breaks, the client can also lose the ID. A retry creates a new ID and may overwrite a later value. A lost native COMMIT reply remains a separate unknown outcome. Use the application's own durable operation identity and result check where the database provides them. See the [SQL retry baseline](../../postgresql-synchronous-replication.md#client-retry-contract).
