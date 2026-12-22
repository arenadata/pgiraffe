# Neon Safekeepers: setup and migration

English | [Русский](adoption.ru.md) · [Dossier](README.md) · [Warehouse scripts](../warehouse-example.md)

**Evidence.** [§8.6, lines 297–315](../approach-comparison.md#86-neon) gives the commands and source checks for Neon `fa504217c61bbcaf5c512d75830564541f917f8f`. A uses local PostgreSQL 17. B uses the hosted [import guide](https://neon.com/docs/import/migrate-from-postgres.md). The warehouse checks and recovery steps below are proposals. [No Neon run, lines 5–11](experiments.md#1-prior-results).

## A. Empty system

1. **Administrator.** Follow [A1–A3](../approach-comparison.md#86-neon) on one Debian or Ubuntu host. Install the build packages, Git, curl, `protoc` 3.15+, Rust and `psql`. Build Neon with its patched PostgreSQL. Plain `cargo neon init` gives [one voter, lines 9–11](admin-experience.md#1-setup-and-component-count). Instead use `cargo neon init --config lab.toml` with a broker, endpoint storage, one pageserver (`no_sync=false`) and three safekeepers (`sync=true`). Give each voter separate persistent storage, an ID and distinct PG and HTTP ports. A complete tested TOML is missing.
2. **Administrator.** Follow A4–A6 to start services, create the tenant and create endpoint `main`. Before starting compute, change `fsync=off` to `fsync=on` in `endpoints/main/postgresql.conf` under the Neon repository directory. Start compute and list endpoints. Record tenant, timeline and address. Use A7 to verify `fsync=on`, `synchronous_commit=on` and `synchronous_standby_names='walproposer'`.
3. **Developer.** Use the printed address. The example uses the local demo role. Run the scripts from their directory. Run setup once on an empty database only.

```sh
DSN='postgresql://cloud_admin@127.0.0.1:55432/postgres'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

4. **Administrator and developer.** Expect order 101 to reserve two units of SKU 1 and leave eight after commit. Follow A7–A8. Check the same WAL history and `flush_lsn` through the COMMIT end on two of three voters. `commit_lsn` is in memory. Safekeepers store WAL, not queryable tables. Isolate the original writer. Start fresh compute from the pageserver on the selected history and run this query there:

```sql
SELECT o.order_id, o.sku, o.qty, s.available
FROM warehouse.orders o JOIN warehouse.stock s USING (sku)
WHERE o.order_id = 101;
```

Require `(101,1,2,8)` before further orders. The demo lacks exact COMMIT tracing and a verified independent recovery sequence. If either check fails, keep clients disconnected and retain the original data. Do not start two writers.

## B. Populated stock PostgreSQL 17

1. **Administrator.** Follow [B1–B4](../approach-comparison.md#86-neon). Verify a backup and rehearse a restore. Prepare an empty hosted PG17 database per source database. Check extensions, grants, roles and PG17 client tools. Use direct, unpooled connections. `neon_superuser` lacks full superuser rights. This path rebuilds objects logically. No in-place `PGDATA` adoption or verified local conversion procedure is available here.
2. **Developer.** Connect to stock PostgreSQL before the write freeze. Replace the hosted address and role with the direct writer details from the project. Supply credentials through libpq.

```sh
SOURCE='postgresql://app@db.internal:5432/warehouse'
TARGET='postgresql://app@ep-example.us-east-2.aws.neon.tech/warehouse?sslmode=require'
DSN="$SOURCE"
```

Run this command only on the source test database with 10 units of SKU 1 and no orders. If order 101 already exists, skip the command. In either case, use the query in A to verify `(101,1,2,8)` on the source.

```sh
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

3. **Administrator.** Block source writes and DDL across databases. Drain transactions and disconnect old application pools. Keep the source frozen through the final dump, restore, validation and switch. Use authorized transfer roles and a separate archive per database as in B3. Run `pg_dump -Fc` then `pg_restore`. Use `-O` only to transfer ownership to the restore role. No continuous catch-up occurs. Check errors, schema, counts, sequences, permissions and the same query on the target. Without service access, voter catch-up and independent recovery remain unverified.
4. **Developer.** Switch the DSN, reopen pools and run the same order command with a fresh ID. Do not rerun setup. Expect order 102 and stock 6. Repeat the query with `102` on a new writer connection.

```sh
DSN="$TARGET"
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

5. **Rollback.** Before any target application write, disconnect target clients, restore `DSN="$SOURCE"` and reopen the source. After a possible write, stop both sides. Resolve uncertain outcomes and reconcile later orders and stock changes before switching back. No reverse copy is automatic.

## Application and deployment limits

- **Required for both paths.** `psql` uses libpq. Keep the warehouse SQL, schema and transaction boundaries. The application needs no voter list or consensus library. Other PostgreSQL drivers, ORMs and pools need separate tests. Use a direct writer connection for session features. Test isolation levels and prepared statements with the selected pool mode. No full compatibility result is available.
- **Failures.** Read after commit on the current writer with a fresh snapshot. A replica can lag. Quorum loss can stall synchronous commit. Compute replacement can cause a timeout or disconnect. No specific SQLSTATE is established. The client or pool reconnects to the hosted endpoint. Locally, the operator supplies the replacement address. Restore session settings and prepared statements. An open transaction cannot resume. After a lost COMMIT reply, the application checks the order and stock on the authoritative history. Retry only after confirming abort. A missing row on an isolated node proves nothing. The scripts do not guarantee deduplication. See [sessions, lines 9–18](user-experience.md#1-connection-and-failover) and [outcomes, lines 20–26](user-experience.md#2-uncertain-commit-outcome).
- **Placement.** The local demo uses loopback. Compute needs WAL connections to voters and page access to the pageserver. Allow broker traffic, pageserver WAL intake and operator HTTP checks. The application needs only SQL network access and suitable grants. It shares no files or memory with the server. Separate Docker containers, Kubernetes pods, VMs or physical hosts need routable addresses instead of loopback and persistent storage for stateful services. The demo proves neither this layout nor its privilege requirements. One host cannot test host loss.
- **Recommended CI.** Use stock PG17 for the scripts and data checks. Run separate Neon jobs for quorum loss, reconnect, uncertain commit, recovery and migration. Generate the lab configuration and report SQL, WAL and recovered-row checks separately.
