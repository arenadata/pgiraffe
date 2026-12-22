# BiHA: deploy and verify a warehouse application

English | [Русский](adoption.ru.md) | [BiHA](README.md)

**Evidence:** The [Enterprise 18.6.0 manual and command sequence, §8.4](../approach-comparison.md#84-biha) describe two starting points. Only an Enterprise instance qualifies for the documented in-place conversion. The warehouse steps and deployment checks below are proposals. No matching BiHA source or executed test is available here.

## A. New system

1. **Administrator:** Follow [§8.4 A1–A2](../approach-comparison.md#84-biha) on `a`, `b`, `c`. Obtain vendor repository access. Install the individual server, client, library and contrib packages as root. Do not initialize a default instance. Synchronize clocks. Check name resolution, SQL and WAL on TCP 5432, control on 5433 and service authentication on all hosts.
2. As the server owner, run A3 on `a` outside the empty data directory. Start Enterprise with its BiHA worker. Set election quorum and minimum node count to two each. Require one synchronous standby without a relaxed minimum. Once `a` is `LEADER_RO` or `LEADER_RW`, run A4 on `b`, then `c`. Start each full physical copy and wait for formation to finish before adding another.
3. Before client access, run A5. Require `a` in `LEADER_RW`, two followers and the expected `biha.get_ssn()` in `biha_db`. Check both streams on the leader with `SELECT application_name,state,sync_state,flush_lsn,replay_lsn FROM pg_stat_replication;`. Check timeline and replay progress on both followers. If formation fails, keep traffic off and diagnose the failed node before another join. [admin-experience.md:5–18](admin-experience.md#1-set-up-an-operational-cluster)
4. **Developer:** Install `psql` and libpq on the client. Use the directory with the two [warehouse scripts](../warehouse-example.md). Allow `app` to connect to `postgres` on all nodes and create the schema on the fresh leader. Configure authentication and `synchronous_commit=on` for the example. Use a single test writer.

```sh
DSN='host=a port=5432 dbname=postgres user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql &&
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

Run setup once. Require a successful commit without replication warnings. Order 101 reserves two units of SKU 1. The next leader read must show 8 of the original 10. Run this independent check after replay:

```sh
id=101
for node in b c; do
  psql -X -v ON_ERROR_STOP=1 "host=$node port=5432 dbname=postgres user=app" \
    -c "SELECT pg_is_in_recovery(),o.order_id,o.sku,o.qty,s.available
        FROM warehouse.orders o JOIN warehouse.stock s USING (sku)
        WHERE o.order_id=$id;"
done
```

Require exactly one `(t,101,1,2,8)` on each follower. Use fresh snapshots. One flush acknowledgment does not prove replay on both nodes. If a check fails, stop new orders and check the leader and replay before any retry.

## B. Populated stock PostgreSQL

**Before — developer:** Use an independent example with the warehouse already initialized, stock 10 and ID 101 unused. Run the existing application on PostgreSQL 17. Confirm order 101 and stock 8. Do not rerun setup.

```sh
DSN='host=old port=5432 dbname=postgres user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

**Administrator:** Follow [§8.4 B1–B4](../approach-comparison.md#84-biha) in order.

1. Update the source to the latest 17 minor. Check extensions, locales, tablespaces, checksums and any 32-bit transaction ID casts. Use `bigint` for those casts. Save configuration and test an isolated backup restore. Install Enterprise separately on the source host (target name `a`). Prepare `b` and `c` as in A. Keep the two binary trees and data directories separate.
2. Use Enterprise `initdb` and `pg_upgrade --check --copy` as in B2. Resolve incompatibilities. Stop writes and DDL, drain sessions, record final counts, sequence values and warehouse rows. Prevent client access and automatic restart of the old writer. Stop both servers. Repeat the upgrade without `--check`. Run generated SQL as directed. Restore configuration and check standalone Enterprise. The vendor also permits `pg_dumpall` and restore. Incompatible page headers exclude `--swap`; do not point Enterprise at stock `PGDATA`.
3. Stop the new instance. Apply A2 and B3: run `bihactl cluster init --convert` on its Enterprise directory. Start and check the leader. Repeat A4–A5. Compare schema, extensions, ownership, grants, counts, sequences and application results with the frozen source. Keep business writes off through these copies and checks. Duration is unknown.
4. After the final changes, run `SELECT pg_current_wal_flush_lsn();` once on the writable leader. Follow the [native streaming check, §8:179–186](../approach-comparison.md#8-setup-and-migration). On each follower, run `SELECT pg_is_in_recovery(), pg_last_wal_replay_lsn();` directly. Within 60 seconds of the sample, require `true` and replay at or beyond that position on the same history. This is a proposed test deadline. Then repeat the order 101 and stock 8 check on both followers. Do not switch clients on timeout, uncertain history or a failed check.
5. Switch the client route and reopen connections. Before new business writes, isolate the target to return to the intact source. After new writes, preserve target data and reconcile those transactions before returning. No automatic reverse migration is established.

**After — developer:** Only the host changes in this configuration. The command uses the next unused order ID, not a replay of 101.

```sh
DSN='host=a port=5432 dbname=postgres user=app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=102 -f order.sql
```

Expect 6 on the leader. Repeat the A check with `id=102` instead of `id=101`. Require `(t,102,1,2,6)` on both followers.

## Both paths: application and deployment limits

- **Required:** Route writes to the current writable leader. Direct `a` works only while it holds that role. A stable endpoint can hide address changes. Optional `--enable-proxima` at fresh initialization permits `DSN='host=a,b,c port=4545 dbname=postgres user=app'` via P2L. Allow proxy traffic between peers. Neither a separate election service nor Raft client code is necessary. The example needs no schema, SQL or transaction changes. Support for every driver, ORM and pool is unverified.
- **Reads and sessions:** Keep the order and reservation in one transaction. Read on the same leader after commit with a fresh snapshot. A follower behind P2F (4547) can lag. Do not assume cluster-wide snapshot isolation. Verify the application's isolation levels on Enterprise. Prepared statements can pin a proxy backend. Session settings, prepared statements and open transactions do not transfer after disconnect. [user-experience.md:5–21](user-experience.md#1-connect-and-run-sql)
- **Failure handling:** A role change can close connections. Without quorum, writes can stop and new P2L connections can wait or fail. Without the required standby, synchronous commit can wait. Exact SQLSTATEs and timing are unknown. Discard broken pooled connections, reconnect and restore session state. Retry a whole transaction only after confirmed failure and when safe. After a lost COMMIT reply, the application must reconcile the ID and reservation on the authoritative history. A missing replica row does not establish failure. Do not assume deduplication. [user-experience.md:23–27](user-experience.md#3-resolve-a-lost-commit-reply)
- **Recommended deployment:** Use separate physical hosts or VMs with persistent storage for each full copy and retained WAL. The network design needs no shared filesystem or cross-host shared memory. The application can run separately with SQL access only. For isolated Docker containers or Kubernetes pods, provide stable identities, separate volumes, service ownership and the same network paths. Vendor support for those deployments and a Kubernetes operator are unverified.
- **Development and CI:** Use stock PostgreSQL for the scripts and transaction tests. On three disposable Enterprise hosts, automate A4–A5 and the direct row checks for both paths. Test client routing, isolation, lost replies, session reset and quorum loss separately. A proxy can hide leader selection, not resolve uncertain commits. [experiments.md:5–39](experiments.md#baseline-and-observations)
