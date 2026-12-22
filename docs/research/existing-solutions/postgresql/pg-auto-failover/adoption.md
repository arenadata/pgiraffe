# pg_auto_failover: setup and migration

English | [Русский](adoption.ru.md)

**Question 7.** Keep the PostgreSQL primary and its tables. Only the new standbys need physical copies. [§8.3, lines 252–263](../approach-comparison.md#83-pg_auto_failover) gives the commands and distinguishes documentation from checked source. The warehouse steps below are proposed checks. [No recorded run:51–53](experiments.md#4-prior-executed-results) establishes an outage bound or confirms package parity with the source pin.

## A. New system

1. **Administrator.** Follow §8.3 A1–A3 on Debian with PGDG. Check PostgreSQL 17, `pg_autoctl` and monitor extension 2.3. Disable automatic cluster creation. Start the monitor database on `m`, then use its URI to register `a` in the empty default group. Wait for `SINGLE`. Register empty `b`, then `c`. Keep a keeper running on each data host. It manages PostgreSQL, replication slots and `pg_basebackup`. Use the example trust settings only in an isolated lab.
2. Allow the application role through HBA on all data nodes. In `postgres`, permit schema creation for setup and table access for orders. On `m` with monitor `PGDATA`, check `pg_autoctl show state`. Require one primary and two `SECONDARY` nodes. With two eligible candidates, [set the required count](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/ref/pg_autoctl_set_formation_number_sync_standbys.rst#L11-L28): `pg_autoctl set formation number-sync-standbys 1`. Check `SHOW synchronous_standby_names` for `ANY 1` with both standbys and `SHOW synchronous_commit` for `on` in the writer session. Check two streaming rows and advancing `flush_lsn` and `replay_lsn` in `pg_stat_replication` during writes. [Operator checks:9–19](admin-experience.md#1-deploy-and-configure).
3. **Developer.** Use `psql` and libpq 17 with the authorized role. From the directory with the [warehouse scripts](../warehouse-example.md), run setup once on the fresh database. Order 101 reserves two units of SKU 1. Expect 8 after commit.

```sh
DSN='postgresql://a,b,c/postgres?target_session_attrs=read-write&connect_timeout=3'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
  psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

4. **Both paths.** One flush acknowledgement does not prove replay on both nodes. After replay, connect directly to each current standby. With no concurrent orders, expect `t,101,1,2,8` on both. If either check fails, withhold traffic. Check roles, replay and logs before rebuilding any disposable follower. Preserve the writer.

```sh
for host in b c; do
  psql -X -v ON_ERROR_STOP=1 "postgresql://$host/postgres" -c \
    'SELECT pg_is_in_recovery(),order_id,sku,qty,available
     FROM warehouse.orders JOIN warehouse.stock USING (sku)
     WHERE sku=1 ORDER BY order_id;'
done
```

## B. Populated standalone PostgreSQL

**Developer, before.** In this separate example the warehouse exists on `a`, with 10 units and no order 101. Record the result (8). If 101 already exists, inspect it instead of submitting it again.

```sh
DSN='postgresql://a/postgres'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

1. **Administrator.** Verify `pg_is_in_recovery()` is false on `a`. Verify a restorable backup and save the configuration. Prepare `m`, `b`, `c` and the CLI as in A. Block new application writes, wait for active transactions to finish and drain the pools. Then record the final order count and stock levels on `a`. Prevent the original service manager from restarting PostgreSQL independently.
2. Follow §8.3 B1–B2. Give `pg_autoctl create postgres` the running PostgreSQL 17 primary's actual `--pgdata`, `--pgport` and `--pgctl`. Preserve authentication and TLS. [Registration requests `SINGLE_STATE`](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/src/bin/pg_autoctl/keeper_pg_init.c#L376-L394). Confirm it on `m` even after a success message. Check [configuration overrides and HBA](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/docs/operations.rst#L34-L46). No primary conversion or major upgrade occurs.
3. Seed only `b` and `c`. Repeat A2 and A4. Compare the saved totals and order 101 on both replicas. Keep normal writes paused through any restart, copy, validation and client switch in this conservative procedure. Duration depends on copy and catch-up time.

**Developer, after.** Reopen connections with the writer DSN. Keep the invocation; only the new order ID differs. Never rerun setup. Repeat A4: both orders must show current stock 6, including `t,102,1,2,6`. Then resume traffic.

```sh
DSN='postgresql://a,b,c/postgres?target_session_attrs=read-write&connect_timeout=3'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

**Rollback.** Before handover, resume the original service. After handover, stop competing managers and isolate any former writer. Confirm the authoritative timeline before restoring service ownership. After promotion or new writes, preserve the current data and WAL. Reconcile later orders before reverting. An old backup alone loses later changes. [Recovery:26–30](admin-experience.md#3-recover-and-upgrade).

## Application and deployment limits

- **Required for failover.** Use writer selection on new connections. The application or pool discards broken connections and restores settings and prepared statements. An open transaction cannot move. Expect a disconnect, a read-only error or no eligible host. Missing required standby replies can block `COMMIT`. Monitor loss prevents automatic role changes but does not itself stop WAL streaming. No Raft quorum error applies. [Session behavior:9–25](user-experience.md#1-connection-and-failover), [proposed outage checks:25–35](experiments.md#2-monitor-outage-fencing-and-rejoin).
- **Recommended.** Bound reconnect attempts. After a lost commit reply, the application checks the order ID, quantity and stock on the confirmed writer. Resolve uncertain history before retrying. Retry only known aborted work as a whole transaction. The scripts do not guarantee deduplication.
- **Unnecessary.** No HA library, consensus logic, schema, SQL or isolation changes. Native transactions and read-after-write on the same writer remain available. Standby reads can lag. Test the actual driver, ORM and pool for multi-host routing and session reset. Only libpq is the reference here.
- **Deployment inference.** The application needs network access, not server privileges. Give the service owner local data and process control. Provide stable DNS, TCP (default 5432) between monitor and data nodes in both directions, among data nodes and from clients to data nodes. Each instance needs persistent private storage with WAL space. No cross-host shared memory or filesystem is necessary. Separate physical hosts, VMs, Docker containers or Kubernetes pods must preserve these identities, volumes and routes. Platform-specific orchestration was not verified.
- **Local development and CI.** Use stock PostgreSQL 17 for SQL and rollback tests. Automate A in four isolated instances for replication tests. Generate the DSN from approved data hosts and check readiness before releasing it. Exercise `pg_autoctl perform switchover`, pool reconnection, lost replies and missing acknowledgements separately. A wrapper can automate these checks but cannot decide an uncertain business outcome.
