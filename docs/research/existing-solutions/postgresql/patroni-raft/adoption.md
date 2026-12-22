# Patroni: setup and migration

English | [Русский](adoption.ru.md) · [Brief](analysis-brief.md) · [Warehouse scripts](../warehouse-example.md)

**Evidence.** [Comparison §8.2:204–250](../approach-comparison.md#82-patroni) gives the commands, YAML and pinned documentation for Patroni 5.0.0. Its built-in Raft store is deprecated. Raft replicates control state. Stock PostgreSQL 18 streams physical WAL. The following procedures combine those sources with proposed checks. [Earlier tests:7–18](experiments.md) cover components, not these procedures or the proposed PySyncObj 0.3.15 combination.

## A. New system

**Administrator.** Use the [common preparation and replay checks:158–186](../approach-comparison.md#8-setup-and-migration), then [§8.2 A1–A4](../approach-comparison.md#82-patroni).

1. Install matching PostgreSQL servers on `a` and `b`, and `psql` on the client. Install Patroni with `psycopg3,raft` in Python 3.12 environments on all three voters. Reserve space for two full database copies and retained WAL. Give each voter separate persistent Raft storage.
2. Apply the example YAML with unique addresses, names and credentials appropriate to the roles. Use one scope. Allow peer traffic on TCP 2222, REST checks on 8008 and SQL and replication on 5432. Check HBA on both data hosts. Start the Raft controller on `c`, then Patroni on `a`. Wait for `initdb` and HTTP 200 from `curl -i http://a:8008/primary`. Start Patroni on `b` for `pg_basebackup`. Only `a` and `b` run PostgreSQL.
3. As administrator on `a`, run `SELECT pg_current_wal_flush_lsn();` once. Run `SELECT state,replay_lsn FROM pg_stat_replication WHERE application_name='b';` until `b` reports `streaming` and reaches the sampled position. Stop on timeout. Then create the `probe` login and set its password as in [§8.1 A3](../approach-comparison.md#81-postgresql), using port 5432. For this fresh test database run `GRANT CREATE ON DATABASE postgres TO probe;` so the script can create `warehouse`. Configure client authentication on both hosts. If initialization fails, keep clients out. Check the lock and data directories before retrying. Never initialize over existing data.

**Developer.** Run the [warehouse example](../warehouse-example.md) from the script directory. Use a password file. The examples assume no other writes to SKU 1.

```sh
DSN='host=a,b port=5432 dbname=postgres user=probe target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

Expect order 101 for two units and a balance of 8 after commit. Stop on any error or uncertain reply.

**Independent check for both paths.** On the writer, sample `SELECT pg_current_wal_flush_lsn();` after commit. As operator, check `SELECT application_name,state,replay_lsn FROM pg_stat_replication;`. Require `b` in `streaming` state. Connect directly with `psql -X -h b -p 5432 -U probe postgres`. Check the same timeline. Wait for recovery to be true and replay to reach the sample. Set a deadline. On timeout, report lag and stop. Read in a fresh snapshot:

```sql
SELECT pg_is_in_recovery(), pg_last_wal_replay_lsn();
SELECT o.order_id, o.sku, o.qty, s.available
FROM warehouse.orders AS o JOIN warehouse.stock AS s USING (sku)
WHERE o.order_id IN (101, 102) ORDER BY o.order_id;
```

Expect `(101,1,2,8)` for A. This proves visibility on `b` at check time. It does not prove a remote flush at commit.

## B. Populated standalone

**Developer before migration.** Start with the existing warehouse schema and 10 units. Use the existing application role. If order 101 already exists, verify it instead of issuing it again.

```sh
DSN='host=a port=5432 dbname=postgres user=probe'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

**Administrator.** Follow [§8.2 B1–B2](../approach-comparison.md#82-patroni) and the [standalone procedure](https://patroni.readthedocs.io/en/latest/existing_data.html).

1. Save configuration and test an isolated backup restore. Compare schema, permissions, counts, order 101 and balance 8. Keep the same major version, paths, port and files on `a`. Match binaries and extensions on `b`. Check `wal_level=replica` or higher, sender and slot capacity, HBA and replication credentials. Restart separately if startup settings require it.
2. Prepare the voters as in A. Point `postgresql.data_dir` at the populated directory on `a`. Preserve external configuration. Start `c`. Disable the old database service without stopping PostgreSQL. Start the configured Patroni service on `a`. After it detects the running writer and acquires leadership, start `b` as in A. Only `b` needs a physical copy. No dump, conversion, `initdb` on `a` or initial write freeze is specified.
3. Schedule `patronictl -c /etc/patroni/patroni.yml restart lab a`. Drain writes for the restart and final comparison. Connections can break. Duration is unknown. Recheck leadership and the original rows on both hosts using A. Reconnect clients to the verified writer, then resume writes.
4. **Return plan (inference).** Before promotion, if `a` still has all writes, isolate `b` and stop Patroni management before restoring sole service control on `a`. Before promotion of `b`, fence `a`. After divergent writes, preserve both histories and reconcile missing orders before rewind or rebuild. Never restart stale `a` as writer. No tested Raft rollback. See [recovery:25–31](admin-experience.md).

**Developer after migration.** Change the route for failover. Keep the invocation and use a new ID. Do not rerun setup.

```sh
DSN='host=a,b port=5432 dbname=postgres user=probe target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

Expect 6 after commit. Repeat A on `b`: both orders must show SKU 1, quantity 2 and the same current balance 6.

## Client and deployment limits for both paths

- **Required:** reach one authorized writer. [libpq](https://www.postgresql.org/docs/18/libpq-connect.html) selects a writable server on connection, not the lock holder. It cannot fence an old writer. A proxy that checks `/primary` can hide topology and preserve an existing endpoint. No Raft client, special driver, ORM, pool, schema, SQL or transaction change is necessary. Test each pool and ORM separately. [Routing and sessions:7–19](user-experience.md).
- **Normal operation:** PostgreSQL isolation and transaction rules apply. Read on the same writer after commit. Standby reads can lag. After reconnect, restore session settings and recreate prepared statements. Temporary objects and open transactions do not transfer.
- **Failures:** loss of the DCS majority can prevent lock renewal and cause demotion. Clients can see disconnects, timeouts or read-only errors. Exact driver codes are unverified. Asynchronous promotion can lose acknowledged writes. Strict synchronous commits can wait without a WAL acknowledgement. [Diagnosis:18–21](admin-experience.md), [transaction outcomes:21–32](user-experience.md).
- **Recommended:** discard stale pool connections. Reconnect and retry a whole transaction only after confirmed abort. If the `COMMIT` reply is missing, the application must check the same ID and effects on the authoritative history. Reconcile conflicting histories and external effects. Absence alone does not prove rollback. Do not assume deduplication.
- **Deployment (inference):** the client needs network access only. Separate physical hosts, VMs, Docker containers or Kubernetes pods need stable addresses and persistent node storage. No cross-host shared memory or file system is necessary. Run Patroni as the database owner. Package and service changes need administrative rights. A watchdog needs device access if enabled. No container or Kubernetes deployment was verified. One host cannot test independent host loss. [Operator settings:9–14](admin-experience.md).
- **Development and CI (proposal):** run the scripts on disposable stock PostgreSQL for SQL tests. Run A and B separately on the three voters for routing, replay lag, lost replies, quorum loss and pool recovery. Automate service ownership, peer reachability and replay checks separately. A healthy voter set cannot certify an order.
