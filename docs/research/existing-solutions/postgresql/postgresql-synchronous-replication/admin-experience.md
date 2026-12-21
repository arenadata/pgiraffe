# PostgreSQL synchronous physical replication: administrator experience

English | [Русский](admin-experience.ru.md)

The fixed topology needs three PostgreSQL servers and a replication connection from each standby to the primary. Fully managed failover also needs failure detection, fencing, promotion control and a writer routing mechanism.

## 1. Set up and change the standby set

Configure replication roles and `pg_hba.conf` on A. Allow enough WAL senders and slots for standby and backup connections. Seed B and C with [`pg_basebackup -X stream -R`](https://www.postgresql.org/docs/18/app-pgbasebackup.html). Assign distinct `application_name` values `b` and `c`, and use a separate physical slot for each standby if slots provide WAL retention. Confirm catch-up before enabling `ANY 1 (b,c)`. Set durability and commit modes to the [reference values](project-overview.md#1-scope-and-reference-configuration).

Add a replacement by seeding it and checking its history and progress before making it an acknowledgement candidate. Removing a sender, slot and synchronous name are separate actions. Remove unused slots after confirming they no longer support any standby. A policy reload around a failure changes the guarantee the operator must track. See [live changes](architecture-analysis.md#4-live-changes-and-promotion).

## 2. Diagnose

| Observation | Check |
| --- | --- |
| Commit waits | On A, `pg_stat_activity.wait_event='SyncRep'`; inspect the active synchronous policy and required count. |
| Standby cannot satisfy the wait | On A, inspect `pg_stat_replication`: `application_name`, `state`, `sync_state`, `sent_lsn`, `write_lsn`, `flush_lsn`, `replay_lsn`. Compare each position to the target on the same history. |
| WAL arrives but reads lag | On the standby, check `pg_stat_wal_receiver` and `pg_last_wal_replay_lsn()`. Check replay pauses and conflicts with hot-standby queries. |
| WAL fills storage or catch-up fails | Check slot `restart_lsn` and `wal_status`, archive availability and filesystem space. An inactive slot can retain WAL. A slot can also lose required segments under a retention limit. |

These observations diagnose progress. They do not prove writer authority or attest that every acknowledged transaction survives promotion.

## 3. Recover and rejoin

Fence A and verify the fence. Identify which reachable history contains the acknowledged writes. Recover missing WAL before permitting a less advanced standby to serve writes. Promote the eligible standby and update client routing. Reconfigure remaining standbys for the new source, and provision retention there. If the surviving history cannot be established, the native baseline gives no rule that makes a forced promotion safe.

Keep the former primary stopped. If it diverged, use [`pg_rewind`](https://www.postgresql.org/docs/18/app-pgrewind.html) only with its required checksums or `wal_log_hints`, `full_page_writes=on`, and the required WAL. Reconfigure its standby settings after rewind. If rewind fails or prerequisites are missing, rebuild from a fresh physical backup. Verify history, replay progress and role before returning the node to service. See the [rejoin decision](../../../../decisions/former-primary-rejoin.md#rejoin-procedure).

Manual operation requires separate decisions for the surviving history, fencing, promotion, routing and restored redundancy. A configured synchronous set removes none of those decisions.

**Sources:** [Standby documentation](https://www.postgresql.org/docs/18/warm-standby.html), [replication settings](https://www.postgresql.org/docs/18/runtime-config-replication.html), [monitoring views](https://www.postgresql.org/docs/18/monitoring-stats.html), [slot view](https://www.postgresql.org/docs/18/view-pg-replication-slots.html), [administration functions](https://www.postgresql.org/docs/18/functions-admin.html), [original study](../../postgresql-synchronous-replication.md#4-what-happens-after-a-failure).
