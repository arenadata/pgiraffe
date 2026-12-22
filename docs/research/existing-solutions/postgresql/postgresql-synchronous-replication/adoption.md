# PostgreSQL synchronous physical replication: adoption

English | [Русский](adoption.ru.md) · [Dossier](README.md) · [Question 7](analysis-brief.md)

Keep the writer and the application. PostgreSQL copies the cluster to two independent standbys. With `synchronous_commit=on` and `ANY 1 (b,c)`, normal commit success requires local flush and one remote flush. Neither standby must have replayed the order yet.

**Evidence.** [Reference:5–11](project-overview.md) pins 18.0. [Source analysis:50–68](architecture-analysis.md) distinguishes WAL transfer from commit waits. [Earlier tests:5–11](experiments.md) used different wait conditions. The following procedures combine PostgreSQL 18 documentation with a proposed example. No warehouse deployment, outage time or package build was verified here.

## A. New system

1. **Operator.** Follow [§8 common installation](../approach-comparison.md#8-setup-and-migration) and [§8.1 A1–A3](../approach-comparison.md#81-postgresql). Install matching 18.x servers on `a`, `b`, `c` and `psql` with libpq on the client. Initialize only `a`. Start it on port 55432 with synchronous names empty. Configure `repl` for physical replication and `probe` for SQL. The shared setup creates a schema. In the isolated test database run `GRANT CREATE ON DATABASE postgres TO probe;` as administrator.
2. **Operator.** Follow A4–A5. Seed `b`, then `c` with `pg_basebackup -X stream -R` and separate slots. Set distinct `application_name` values and start both. Check both streams and replay as below before enabling `synchronous_standby_names='ANY 1 (b,c)'` on `a`. Reload and check both `quorum` candidates. If a copy fails, leave waits disabled, repair the copy and withhold the replicated service.
3. **Developer.** Extract [the warehouse scripts](../warehouse-example.md). Run from their directory on an empty test database. Use the `probe` password from A3. Run setup once. Reserve two units of SKU 1 and read **8** on the writer after commit.

```sh
DSN='host=a port=55432 dbname=postgres user=probe target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

## B. Existing standalone server

1. **Before.** Assume a compatible 18.x writer `a` on 5432 with the same logged tables and initial stock 10. Run this order once before migration. Expect order 101 and stock 8.

```sh
DSN='host=a port=5432 dbname=postgres user=probe target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

2. **Operator.** Follow [§8 backup and restore checks](../approach-comparison.md#8-setup-and-migration) and [§8.1 B1–B2](../approach-comparison.md#81-postgresql). Keep the service, data directory and port. Match libraries, architecture and tablespace paths. Unlogged contents do not replicate. Skip `initdb`, conversion and `setup.sql`. Enable missing sender, slot, listener and access settings. Restart only for startup settings that changed. Copy external configuration separately. Seed both standbys online using port 5432 throughout. Writes can continue during copying. Reserve the test SKU for this example.
3. **Switch.** Verify order 101 and stock 8 on both replicas as below. Change `synchronous_standby_names` from `''` to `'ANY 1 (b,c)'` and reload as in A5. Verify `SHOW synchronous_commit;` returns `on` for the application. Only subsequent synchronous commits use this policy. No writer change or client cutover occurs.
4. **After.** Keep the configuration and code. Change only the input ID. Expect order 102 and stock **6**. Repeat the replica check.

```sh
DSN='host=a port=5432 dbname=postgres user=probe target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

## Check and return for both paths

Require a normal commit reply without a replication warning. As operator, use the [§8 native streaming queries](../approach-comparison.md#8-setup-and-migration). Sample `pg_current_wal_flush_lsn()` on `a` after commit. Check `pg_stat_replication` for both names in `streaming`. On each standby require recovery and replay through the sample on the same history. Limit the wait and report lag. Then read in a fresh snapshot. Set `PORT=55432` for A or `PORT=5432` for B. Expect one row per completed order, each with SKU 1 and quantity 2, and the current stock.

```sh
for h in b c; do
  psql -X -v ON_ERROR_STOP=1 -h "$h" -p "$PORT" -U probe -d postgres \
    -c 'SELECT order_id,sku,qty,available FROM warehouse.orders JOIN warehouse.stock USING (sku) WHERE order_id IN (101,102) ORDER BY order_id;' || exit 1
done
```

To roll back before promotion, restore the previous wait policy and reload. This preserves later writes on `a` with the previous durability. Stop retired replicas and drop only unused slots. Do not restore an old backup over later writes. To change writers, fence `a` first. Establish which history contains acknowledged writes, recover missing WAL, then promote and redirect clients. Keep the former writer isolated until reconciliation and `pg_rewind` or rebuild. If history is uncertain, stop. [Operations:17–30](admin-experience.md)

## Application and deployment for both paths

- **Required.** Use a PostgreSQL connection to the writer for orders and fresh reads. Keep one connection for each transaction. Ordinary SQL, isolation levels and session semantics apply. No replication driver, ORM changes, schema rewrite, Raft client or topology discovery is necessary. A standard pool or ORM can use the normal protocol. Verify its session and prepared statement handling separately. No specific product was tested.
- **Failures.** Loss of both eligible standbys can block commit after local commit. There is no election or guaranteed quorum error. A disconnected client can get a connection error. A standby can reject writes as read-only. Cancellation can return success with a warning. The pool or application must reconnect to the verified writer and restore session settings and prepared statements. Open transactions cannot move. After a lost reply, the application must reconcile the ID and payload on the authoritative history. Absence during an unresolved commit is inconclusive. Never retry blindly. [Client behavior:5–21](user-experience.md)
- **Placement (inference).** Use independent persistent volumes and local PostgreSQL memory per server. No shared disk or cross-host shared memory is needed. Separate Docker containers, Kubernetes pods, VMs or physical machines can provide these resources. Give each a stable address. Allow standby TCP connections to `a` and test-client connections to all three. Use a service account with directory access. Only the operator needs installation and role administration privileges. The application can run separately. These placements are not certified here.
- **Recommended.** Use standalone stock PostgreSQL for SQL tests. In CI repeat A with three isolated data directories and distinct ports on a shared host. Test lag, loss of both streams, lost replies and reconnects separately. A shared host cannot test independent host failures. Automate slot naming, catch-up checks and writer routing. Keep fencing and history checks explicit.
