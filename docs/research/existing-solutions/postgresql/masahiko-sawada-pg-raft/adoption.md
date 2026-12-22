# Masahiko Sawada's pg_raft: setup and migration limits

English | [Русский](adoption.ru.md)

[Dossier](README.md) · [Brief answers](analysis-brief.md) · [Warehouse example](../warehouse-example.md)

**Neither path produces a replica.** In the default build at `320d2cb89a5a971ed2b3f9430b16a5ed20344da1`, the leader proposal code is disabled. The follower can report success without appending the message. No mechanism applies warehouse transactions on peers. See [source findings, README.md:23–29](README.md#state-and-execution). The following checks are proposals, not test results.

## A. New system

**Administrator.** For a stock control, prepare three independent writable PostgreSQL instances on one test host. Use separate data directories and loopback ports 55431, 55432 and 55433. Allow the test user to connect to `postgres` and create the example schema. Configure no replication.

For a separate extension trial, follow [§8.9, A1–A5, approach-comparison.md:348–352](../approach-comparison.md#89-sawada) in order on fresh instances:

1. Use the candidate PostgreSQL build and matching C tools, PGXS, `pg_config` and libpq. No supported release or OS package list is known. Stop on build or startup failure.
2. Install with permission to write PostgreSQL installation files. Set preload and database parameters before startup. As administrator, create the extension and one local node per instance.
3. Check distinct node IDs, group 1042, both peer records per instance and authenticated peer connections. Compare worker logs and catalogs after restart. Stop on any mismatch. An election does not establish replica readiness. See [admin-experience.md:11–22](admin-experience.md).

**Placement (inference).** Workers and backends share memory inside one instance. Peers use SQL over libpq. Neither the application nor peers need a shared filesystem or cross-host shared memory. Separate Docker containers, Kubernetes pods, VMs or physical hosts would need reachable addresses instead of loopback, peer authentication and separate storage. None of these deployments is verified. The application only needs SQL access to its selected server. See [README.md:21–25](README.md#finding).

**Developer.** Extract the two [warehouse scripts](../warehouse-example.md). Run setup once per fresh database. Use `psql` with libpq and the configured test role. Submit order 101 only to A.

```sh
set -e
for port in 55431 55432 55433; do
  DSN="host=127.0.0.1 port=$port dbname=postgres"
  psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql
done
DSN='host=127.0.0.1 port=55431 dbname=postgres'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
for port in 55431 55432 55433; do
  psql -X -v ON_ERROR_STOP=1 "host=127.0.0.1 port=$port dbname=postgres" \
    -c 'SELECT available FROM warehouse.stock WHERE sku=1;
        SELECT order_id,sku,qty FROM warehouse.orders WHERE order_id=101;'
done
```

Expect A to show 8 and `(101,1,2)` after commit. Expect B and C to show 10 and no order. This negative control checks independent databases, not recovery. Investigate unexpected copies or errors before reuse. Reset disposable instances rather than promoting a peer. [Planned checks, experiments.md:46–66](experiments.md).

## B. Populated stock PostgreSQL

**Administrator.** [§8.9, B1, approach-comparison.md:353](../approach-comparison.md#89-sawada) stops before changing the source.

1. Keep the existing backup and recovery procedure. Check the original writer, database and order 101 with the queries above. Use a disposable populated fixture for the example.
2. No source version or data directory qualifies for replicated adoption. Preloading after restart only enables local setup. No conversion, initial snapshot or continuous catch-up exists. A generic restore copies one state only. See [analysis-brief.md:17–19](analysis-brief.md#3-initial-state-and-catch-up).
3. Keep the original writer and endpoint. No write pause is necessary to stop here. No replica check, fencing, cutover, outage estimate or rollback procedure exists. If another server accepts writes, preserve both histories and reconcile them before redirecting clients. Returning to an old backup alone loses later changes. See [admin-experience.md:26–30](admin-experience.md).

**Developer.** Before and after the blocked migration, use the same configuration and code. Run **one** block only, with order 101 present, stock 8 and ID 102 unused. Do not rerun setup.

Before:

```sh
DSN='host=127.0.0.1 port=5432 dbname=postgres'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

After (source retained):

```sh
DSN='host=127.0.0.1 port=5432 dbname=postgres'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

Repeat the two queries on port 5432 for ID 102. Expect `(102,1,2)` and stock 6 on the source only. This verifies local operation, not migration.

## Application contract and CI for both paths

- **Required:** keep reads and writes on the same database. Local PostgreSQL transaction and isolation rules apply. A new transaction there can read the committed order. No peer visibility follows. An election or quorum loss has no defined SQL error or automatic routing effect.
- **Unnecessary:** changes to SQL, schema, transaction boundaries or drivers for local use. No Raft API, topology logic, ORM or pool is required. Specific driver, ORM and pool combinations remain untested.
- **Recommended:** after disconnect, the application or pool reconnects to the original writer and restores session settings and prepared statements. An open transaction cannot resume. After a lost `COMMIT` reply, the application must resolve the outcome against the authoritative order and stock records before retrying. No automatic deduplication exists. See [user-experience.md:7–21](user-experience.md).
- **CI proposal:** automate the stock control and populated fixture. Test extension build, peer ID checks, restart and worker elections separately. Automate peer registration and compare actual rows, not heartbeat counts. Stock CI cannot test worker behavior. Neither run can certify replicated failover. [Evidence limits, experiments.md:7–19](experiments.md).
