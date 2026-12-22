# pgElephant/pgraft: Adoption

English | [Русский](adoption.ru.md)

[Dossier](README.md) · [Answer 7](analysis-brief.md) · [Warehouse scripts](../warehouse-example.md)

**Neither path replicates orders.** At `835bf392`, the [upstream contract](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L370-L378) excludes SQL and DDL. Raft applies key/value (KV) operations outside native WAL replay. The examples below are proposed negative controls. Only the [library test](experiments.md#1-prior-execution) ran here.

## A. New system

**Administrator.** For stock SQL alone, install PostgreSQL 18 and `psql` on one Ubuntu host. To demonstrate the boundary:

1. Follow [§8.8 A1–A2](../approach-comparison.md#88-pgelephant) on three independent writable servers. Build the C extension and Go library with matching PostgreSQL headers, Go 1.23+, json-c and pkg-config. No etcd service is necessary.
2. Preload `pgraft`. Use the same ordered member list, token and `new` state. Give each member a unique name, private HTTP peer address and persistent directory outside `PGDATA`.
3. As administrator, restart each server and create the extension in `postgres` per §8.8 A3. Check membership and leader ID. Run A4 on a fresh group: put `greeting` on the leader and read `hello` on all three. This is an upstream test expectation. If it fails, stop KV acceptance. Never switch SQL traffic on this result.
4. On node 1 only, as the local `postgres` administrator, run `createuser warehouse` and `createdb -O warehouse warehouse`. For this control, use a matching local OS account `warehouse` with peer authentication.

**Developer.** Run the extracted scripts as `warehouse` on node 1. Initialize once on the empty database.

```sh
DSN='host=/var/run/postgresql port=5432 dbname=warehouse user=warehouse'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

Expect order 101 for two units of SKU 1 and stock 8 after commit. On untouched nodes 2 and 3, run `psql -X -d postgres -c "SELECT datname FROM pg_database WHERE datname='warehouse'"` as `postgres`. Expect zero rows even after KV convergence. No SQL replica exists for an independent read or recovery. Keep node 1 and its backups.

## B. Populated stock PostgreSQL

**Administrator.** [§8.8 B1–B2](../approach-comparison.md#88-pgelephant) stops SQL migration at eligibility. `existing` joins a KV group. The upgrade script updates extension objects. Neither a dump nor a file copy supplies ongoing table replication. No SQL catch-up, fencing, downtime or cutover is necessary if you keep the original service unchanged.

**Starting state.** Use one populated stock PostgreSQL 18 server without pgraft or replication. To prepare this fixture from scratch, skip A steps 1–3. On the stock server, follow step 4 and run A's warehouse scripts once.

**Developer, before.** Prevent concurrent orders during this check. Do not rerun setup. Verify order 101 for two units of SKU 1, stock 8 and no order 102:

```sh
DSN='host=/var/run/postgresql port=5432 dbname=warehouse user=warehouse'
check() {
  psql -X -v ON_ERROR_STOP=1 "$DSN" -c 'SELECT order_id, sku, qty FROM warehouse.orders WHERE order_id IN (101,102); SELECT available FROM warehouse.stock WHERE sku=1;'
}
order() { psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id="$1" -f order.sql; }
check
```

**Administrator, optional KV installation (inference).**

1. Back up the database and configuration. Retain the original `PGDATA` without conversion. Provision two fresh PostgreSQL 18 servers. Install the same pgraft build on all three per §8.8 A1.
2. Configure all three as one `new` KV group per §8.8 A2. Append `pgraft` to the original server's preload list. Preserve its other entries.
3. Restart all three and complete §8.8 A3–A4. The restart interrupts service for an unknown duration. Repeat the SQL checks before accepting writes.

If startup fails, restore the previous configuration and restart the original server. Preserve current data and WAL for later SQL writes. Restoring an old backup alone loses later changes and cannot reverse independent KV effects. See [admin-experience.md:17–22](admin-experience.md#2-diagnose-and-recover).

**Developer, after.** With or without KV, use the same shell, connection settings and code:

```sh
DSN='host=/var/run/postgresql port=5432 dbname=warehouse user=warehouse'
check
# Continue only with order 101, stock 8 and no order 102.
order 102
check
```

Expect both orders and stock 6 locally. Only if you installed KV, repeat A's peer check. Electing a peer as KV leader does not transfer orders.

## Application and deployment limits

- **Required for both controls:** `psql`/libpq and one SQL writer. No schema, SQL, isolation, transaction or driver change is necessary. A standard driver, ORM or pool can use that server in principle. Specific products are untested. Keep each transaction on one connection. Read committed changes on the writer with a fresh snapshot. Prepared statements and session state stay with the backend.
- **Failures:** KV elections and quorum loss do not gate native SQL commits or redirect clients. If PostgreSQL disconnects, the client or pool must reconnect to the writer and restore session state. After a lost `COMMIT` reply, the application must reconcile the order ID and contents with the writer. Wait for a definitive outcome before retrying. Do not assume deduplication.
- **KV only:** grant mutation functions separately. Map the leader ID to a SQL endpoint. A former leader can return `ERROR`. Without a majority, new proposals cannot commit. A ten-second timeout can return `NULL`; query `pgraft.command_status` with the call ID if available. Follower reads can lag. SQL rollback cannot reliably undo a KV write. See [user-experience.md:11–25](user-experience.md#3-unknown-results-and-safe-retries).
- **Placement (inference):** [shared memory](project-overview.md#1-programs) is local to each PostgreSQL instance. No shared disk or cross-host memory is necessary. Separate physical hosts, VMs, Docker containers or Kubernetes pods need stable identities, separate volumes and mutual private TCP access on 7001. Peer traffic is [unencrypted](admin-experience.md#1-set-up-and-change-membership). Remote clients need SQL access, authentication and a host DSN instead of the socket. No orchestration or platform validation here.
- **Recommended:** use stock PostgreSQL for warehouse development and CI. For KV election, quorum loss and delayed reads, use the [three-instance test plan](experiments.md#common-proposed-configuration) with separate ports and directories. Automate peer ordering, leader lookup and marker checks. Keep SQL readiness separate. No routing helper can replace table replication.
