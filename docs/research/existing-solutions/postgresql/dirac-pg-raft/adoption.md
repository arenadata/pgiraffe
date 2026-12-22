# Dirac: setup and migration

English | [Русский](adoption.ru.md) · [Brief](analysis-brief.md) · [Warehouse scripts](../warehouse-example.md)

**Question 7.** Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, PG/libpq 18.7. The proxy routes new sessions to the serving primary. PostgreSQL executes the transaction. Raft agrees on WAL bytes. Each standby replays them separately. A commit reply does not prove standby visibility. [Mechanism:33–35](commit-barrier-analysis.md#question-5).

## A. New system

**Administrator.** Follow [§8.5 A1–A5: commands and settings](../approach-comparison.md#85-dirac) in order. These steps combine upstream instructions and source review. The warehouse checks below are proposals.

1. Build on a disposable Linux host. The installer clears `/opt/pg_raft/*` and `external/BUILDS`. Supply GCC 14/C++23, libfuse 2, liburing and `/usr/bin/rsync`. Deploy the matching patched PG, `pg_raft_wal` and daemon on db1–db3. Use `wal_capture="hook"`, `commit_wait="fsync"` and both ledger sync flags `true`. Keep `fsync` and `synchronous_commit` on. Default FUSE capture instead needs mount permission and `/dev/fuse`.
2. Give each service account persistent local data and a local socket directory. Share only the empty cluster backup directory across hosts. Keep identical ordered server lists. Allow peer traffic on 7001 and proxy access to PG on 5442 and node status on 7001. Set PG access rules before bootstrap. Run `pg_raft_initdb` once, then `pg_raft_node` with IDs 0–2 on the respective hosts. Each node restores and starts PG. No separate Patroni or etcd.
3. Start `pg_raft_proxy`. Check `/primary` and `/status.json` on 8080, then SQL on 5432. Require `pg_is_in_recovery()` false. If no primary serves, stop rollout and inspect election, restore and promotion logs. Do not initialize again. For A only, as an authorized administrator, run `psql -h proxy-host -p 5432 -d postgres -c 'CREATE ROLE app LOGIN'` then `createdb -h proxy-host -p 5432 -O app shop`. Arrange authentication separately. [Administration:15–23](admin-experience.md#1-set-up-and-operate-the-cluster).

**Developer.** Extract the linked scripts. Use `psql` with libpq credentials. Run setup once in the empty database. Order 101 reserves two units of SKU 1. Expect 8 after commit.

```sh
DSN='host=proxy-host port=5432 dbname=shop user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

**Independent check for A and B.** Ports 5433–5435 select [fixed nodes, not roles:21](user-experience.md#1-connect-and-resume). Accept only rows with `in_recovery = true` (`t` in psql). Repeat on each standby with fresh snapshots and a deadline. An absent table can mean replay lag. If the role changes, select a standby again. Stop on timeout. A Raft index or `/health` is insufficient.

```sh
REPLICA='host=proxy-host port=5433 dbname=shop user=app'
psql -X -v ON_ERROR_STOP=1 "$REPLICA" -c 'SELECT pg_is_in_recovery() AS in_recovery, pg_last_wal_replay_lsn() AS replay_lsn, order_id, sku, qty, available FROM warehouse.orders JOIN warehouse.stock USING (sku) WHERE order_id IN (101,102) ORDER BY order_id;'
```

Expect `(t,<LSN>,101,1,2,8)` without concurrent orders. **Saved test, not this script:** three local nodes with hooks and both sync flags showed initial schema lag, then three rows. The standby rejected writes. [§8.5 A6 and linked test results](../approach-comparison.md#85-dirac).

## B. Populated standalone PostgreSQL

**Before.** Use a separate source with the warehouse schema and 10 units. Run once if order 101 is absent and the initial state matches. Otherwise use the existing order and its actual baseline.

```sh
DSN='host=old-db port=5432 dbname=shop user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

**Administrator.** [§8.5 B1–B3: exact dump and restore commands](../approach-comparison.md#85-dirac). Source review found no PGDATA adoption or format converter. Bootstrap creates a temporary cluster and rejects a store with backups. This offline logical copy is a generic PostgreSQL proposal. PG 18 dump tools read 9.2–18. That range does not certify Dirac compatibility.

1. Restore an independent backup in isolation. Rehearse A on separate storage through SQL readiness only. Check extensions, locales, roles and tablespace paths. Do not create the example role or database twice.
2. Stop writes and DDL, drain transactions and block application access to the old writer. Keep administrator access for final dumps. Export globals and each database. Review role conflicts and paths. Restore globals, create matching empty databases from `template0`, then restore archives through 5432. No incremental catch-up is established.
3. Compare schemas, grants, owners, counts, sequences and order 101 with the frozen source. Sample `SELECT pg_current_wal_flush_lsn();` on the target primary. Repeat A's query on both standbys. Require `in_recovery = true` and `replay_lsn` at or above the sample on the same history for each row. Keep writes off from final dump through validation and pool switch. Duration unknown. On failure before new business writes, isolate the target and reconnect to the intact source.

**After.** Replace the endpoint, drain old connections and reopen the pool. Do not rerun setup. Use fresh ID 102. Expect 6 and both orders on each caught-up standby. The join shows current stock for both rows. After target writes, preserve and reconcile all new changes before returning to the source. No automatic reversal is established.

```sh
DSN='host=proxy-host port=5432 dbname=shop user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

## Both paths: application and deployment

- **Required:** use the main endpoint for writes and immediate reads. PostgreSQL controls isolation and snapshots. No full isolation matrix was tested. The saved libpq test covered transactions and prepared statements within one session. Other drivers, pools and ORMs need checks. No Raft library, topology discovery, schema, SQL or transaction rewrite is necessary for this example.
- **Failures:** quorum loss can stall the flush. No specific SQLSTATE is established. With no primary, the proxy can hold startup traffic for 30 seconds by default. Controlled handover produced `CONNECTION_BAD` without SQLSTATE. Discard broken connections. The application or pool must reconnect and restore settings, temporary objects and prepared statements. An open transaction cannot resume. [Client evidence:17–23](user-experience.md#1-connect-and-resume).
- **Recommended:** bound waits. If the COMMIT reply is missing, the application must check the same order ID, SKU and quantity on the serving primary. Resolve uncertain history before retrying. Never infer failure from a stale replica or retry blindly. Dirac has no result journal. [Limits:27–31](user-experience.md#2-resolve-a-lost-commit-reply-before-retry).
- **Placement and CI (proposal):** the application needs only network access to the proxy. Physical hosts or VMs need the listed paths and ports. Separate Docker containers or Kubernetes pods need stable identities, persistent per-node volumes, local PG resources and the shared backup mount. No cross-host shared memory is required. Isolated filesystems alone are insufficient. No verified orchestration recipe. Run SQL tests on stock PG. For cluster CI use three local instances with distinct ports and directories, one store and a proxy. Repeat A, rehearse B and test lag, handover, quorum loss and lost replies. [Local fixture:§8.5 A6](../approach-comparison.md#85-dirac).
- **Simplify:** reuse automatic member restore and primary routing. Package matching binaries. Automate store, ID, port and replay checks. Keep transaction outcome checks in the application.
