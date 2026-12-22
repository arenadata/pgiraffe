# PolarDB X-Paxos: setup and migration

English | [Русский](adoption.ru.md) · [Dossier](README.md) · [Warehouse scripts](../warehouse-example.md)

**Evidence, 2026-12-22.** [README.md:5–13](README.md) identifies the public fork and source review. [§8.7](../approach-comparison.md#87-polardb) links the PG 11.2 baseline, installation guide and checked scripts. The warehouse checks and offline copy below are proposals. We did not run them.

## A. New system

1. **Operator.** Follow [§8.7 A1–A2](../approach-comparison.md#87-polardb) on one disposable Linux host. The example uses CentOS 7, GCC, make, Bash, sudo for packages and SSH to localhost. Check package availability. Use the fork's binaries and libraries. `./onekey.sh standalone` builds, deploys and starts three instances through `pgxc_ctl`. **Use empty paths: the script runs `clean all`.** Mode `all` has no replicas.
2. **Operator.** Check [A3–A4](../approach-comparison.md#87-polardb) before accepting traffic. Expect `datanodeRepNum=2`, `datanodeSlaveType=(3)`, `polar_enable_dma=on`, `hot_standby=on` and `synchronous_commit=on`. Inspect `pg_stat_replication` and `polar_dma_cluster_status` in `postgres`. Provide `polar_monitor` for the latter. Verify the leader, member roles and streams. Port 11001 has a learner label in the template. Do not count it as a voter by port alone. If checks fail, keep clients out. Inspect logs and configuration before rebuilding a disposable target.
3. **Developer.** Use the fork's `psql` and libpq on the host. Assume local socket access, a role with database creation rights and a verified writer on 10001. In the directory with the two scripts, run:

```sh
createdb -p 10001 -T template0 app
DSN='port=10001 dbname=app target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

4. **Both.** With no other orders, expect order 101 to reserve two units of SKU 1. Read 8 after COMMIT on the writer. Use the [§8 row check](../approach-comparison.md#8-setup-and-migration) to sample the writer flush LSN. Check consensus progress separately. On each confirmed readable data follower, wait for replay through that LSN on the same history. Example for 10101:

```sh
psql -X -v ON_ERROR_STOP=1 -p 10101 -d app \
  -c 'SELECT pg_is_in_recovery(), pg_last_wal_replay_lsn();' \
  -c 'SELECT order_id, sku, qty, available FROM warehouse.orders JOIN warehouse.stock USING (sku) WHERE order_id=101;'
```

Require recovery and one row `(101,1,2,8)` in a fresh snapshot. Set a time limit. Report lag or unavailable SQL separately. A logger cannot replay rows. A consensus index is not an LSN. This check does not prove survival of host or power loss. See [admin-experience.md:18–31](admin-experience.md#2-diagnose) and [README.md:5–9](README.md).

## B. Populated stock PostgreSQL

1. **Operator.** No verified version matrix, in-place PGDATA adoption or conversion script. A learner needs compatible physical state. Rehearse A1–A2 above on a separate target. Restore an independent backup in isolation. Compare versions, locales, extensions, schema, tablespaces, roles and grants. PG 11 `pg_dump` rejects newer servers. A newer dump may fail on this fork. Stop if rehearsal fails. See [§8.7 B1–B3](../approach-comparison.md#87-polardb).
2. **Developer, before.** Example: the existing `app` has SKU 1 with 10 units and no order 101. Run this once on stock PG before the freeze. If 101 already exists, verify it instead.

```sh
DSN='port=5432 dbname=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

3. **Operator.** Block new writes and DDL on the source. Wait for existing transactions to finish and close all pool connections to the old writer. Keep the source isolated from writes through export, import, validation and cutover. Duration unknown. Run [B2–B3](../approach-comparison.md#87-polardb) with source-compatible tools. Map globals, install compatible extensions and restore SQL into a new `app` on the leader. This rebuilds relations. Do not run `setup.sql`. Compare counts, sequence values, permissions and application queries with the frozen source. Verify 101 and 8 on the leader and followers as in A4.
4. **Developer, after.** Keep the old writer isolated. Change the connection settings and reconnect to the new leader. Run the same code locally on the new leader with a fresh ID:

```sh
DSN='port=10001 dbname=app target_session_attrs=read-write'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

5. **Both.** Repeat A4 with `order_id=102`. Expect `(102,1,2,6)`. Before any new target writes, isolate the target to return to the source. After 102 or any other new write, preserve and reconcile changes first. No reverse sync is established.

## Client and deployment limits for both paths

- **Required:** route writes and immediate reads to the accepted leader. Physical streaming carries WAL. DMA waits for consensus on WAL positions before normal synchronous commit publication. Replay is separate. Use fresh snapshots. Full isolation-level equivalence and fresh reads from an isolated former leader are unproved. See [architecture-analysis.md:138–150](architecture-analysis.md#5-replication-and-wait-modes) and [user-experience.md:7–25](user-experience.md#1-normal-operation).
- **Failures:** quorum loss can stall COMMIT. A failed wait or demotion can close the connection. No fixed SQLSTATE or delay is established. The application or pool reconnects after the operator confirms the new writer. `read-write` checks writability, not quorum. Recreate settings and prepared statements. Temporary tables and open transactions do not move. After a lost reply, the application checks the order ID and payload on the accepted history. Resolve uncertainty before retrying the whole transaction. Never assume automatic deduplication. See [user-experience.md:27–33](user-experience.md#3-lost-commit-reply).
- **Unnecessary for this example:** changes to SQL, schema or transaction boundaries, a Paxos library or topology logic behind a managed writer address. **Recommended:** verify other drivers, ORM mappings and pool resets on this fork. Compatibility is untested.
- **Placement:** each instance needs its own data, WAL and DMA storage. No cross-host shared memory or shared filesystem is indicated. A remote application needs SQL access and authentication. Peers also need replication access and consensus ports (SQL port plus `polar_dma_port_deviation`, default 10000). Separate Docker containers, Kubernetes pods, VMs or physical hosts need stable addresses, persistent volumes and adapted SSH deployment. No verified recipe for these layouts. See [admin-experience.md:7–16](admin-experience.md#1-deploy-and-configure).
- **Local development and CI:** stock PG can check the warehouse SQL only. Automate A on a disposable runner. Test replay, quorum loss, reconnection, lost replies and B on the fork. Automate version checks and writer discovery. Keep cleanup separate from import and keep outcome checks in the application.
