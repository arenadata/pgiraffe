# Patroni: evidence and planned experiments

English | [Русский](experiments.ru.md)

The [prior tests](#1-prior-executed-results) cover policy logic and one library restart boundary. No new experiments ran. The plans below separate [client-visible commit outcomes](#3-client-and-visibility-test), [sync policy interruption](#4-quorum-policy-transition-test) and [control membership changes](#5-control-membership-and-bootstrap-test).

## 1. Prior executed results

- At the pinned Patroni revision, 19 upstream `test_quorum.py` cases passed under Python 3.12. This covers the exercised resolver transitions, including interrupted transition recursion. It does not cover distributed PostgreSQL failures.
- At PySyncObj 0.3.8, the source harness refused a second vote in term 7 before reopening the journal. After reopening under a new object, it started at term 0 and granted the second vote in term 7. The transport was a substitute; the vote handler and file journal were real. The [portable reproduction](experiments/README.md) includes package hashes and results. Neither run tested a Patroni deployment, a process kill or power loss.

**Sources:** [earlier result log](experiments/results.txt), [portable run log](experiments/pysyncobj-portable-rerun.log), [dependency analysis](architecture-analysis.md#dependency-is-a-real-evidence-boundary).

## 2. Shared configuration for the proposed runs

Use the [pinned Patroni source](project-overview.md#1-scope-and-source), stock PostgreSQL 18.0, Python 3.12 and the [PySyncObj 0.3.15 distribution](https://pypi.org/project/pysyncobj/0.3.15/) as a proposed integration pin. First verify startup, health and local replication. Record the full environment and dependency hashes. Compatibility and behavior of 0.3.15 are untested here. Stop the run at preflight failure; do not silently substitute versions or extrapolate the 0.3.8 result.

- Use data nodes A, B and C. Start with A primary and all three as built-in DCS voters. For each host use PostgreSQL `5432`, REST `8008` and Raft `2222`. List the other two addresses as `partner_addrs` and give each voter its own persisted `raft.data_dir`. Use the default library timing through Patroni.
- Set `ttl: 30`, `loop_wait: 5`, `retry_timeout: 10`, `failsafe_mode: false`, `check_timeline: true`, `maximum_lag_on_failover: 1048576`, `postgresql.use_pg_rewind: true` and `postgresql.use_slots: true` in dynamic configuration. Set `fsync=on`, `synchronous_commit=on`, `wal_log_hints=on` and `wal_keep_size=256MB` in PostgreSQL. Record actual retention and avoid crossing its limit except for the explicit missing-WAL case.
- Set `synchronous_mode: quorum`, `synchronous_mode_strict: true`, `synchronous_node_count: 1` and `maximum_lag_on_syncnode: -1`. Set watchdog mode `off` for the process-controlled tests. Before promoting a replacement, stop the old PostgreSQL server and verify it stopped. These runs cannot establish whole-host fencing.
- Use direct health and SQL connections to each node and a single TCP route that polls `/primary` each second. Disable automatic driver retries and record timestamped route changes, client replies and errors. Use a table with a unique operation identifier and payload. Record PostgreSQL timelines, LSNs and replication state; record DCS leader, voter list and `/sync` independently.

**Sources:** [Patroni Raft settings](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L205-L247), [dynamic policy and PostgreSQL settings](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/dynamic_configuration.rst#L33-L57), [original failure-test proposal](../../patroni.md#4-promotion-recovery-and-failure-test), [user contract](user-experience.md#3-transactions-and-retry).

## 3. Client and visibility test

**Hypothesis.** A lost COMMIT reply can hide a retained transaction. Cancellation or `local` can expose a transaction on A that does not exist on the new primary.

1. **Lost reply, healthy streaming:** start a session through the route and create a temporary table. In that session, insert marker `lost-reply` in a transaction. Use a fixed test relay to pass COMMIT to A and discard its response. Confirm the marker on A and at least one standby through observer connections. Stop A with its agent and wait for automatic promotion. Reconnect through the route and query the marker and temporary table.
2. **Local visibility without remote ACK:** restore the original topology. Block only PostgreSQL replication between A and both standbys. Keep Raft and REST connectivity. Verify A still holds the leader key and the standby LSNs do not advance. On A, insert marker `canceled` with `synchronous_commit=on`; wait for COMMIT to register a `SyncRep` wait and cancel it from a second session. Insert marker `local` in a separate transaction with `SET LOCAL synchronous_commit='local'`. Read both markers from another session on A. Stop A and restore peer connectivity among the surviving nodes as needed for their election.
3. **Observe and decide:** success for the first hypothesis means one retained marker despite no client reply and no transferred temporary table. Success for the second means a visible marker or local success on A, an eligible promoted survivor, and missing markers there. Any successful ordinary synchronous wait with both replication paths blocked, missing retained marker after confirmed eligibility and replay, or session state present after reconnect requires investigation. If promotion cannot occur, record the eligibility and quorum state; the missing-marker comparison is inconclusive.
4. **Recover:** keep A offline until its divergent history is recorded. Rejoin using rewind; verify the new timeline and row counts. Repeat from a fresh baseline without the WAL required for rewind to test the reinitialize path. Record time to safe service separately from time to redundancy.

**Limit:** this schedule tests a controlled reply drop and server cancellation. It does not cover arbitrary timeout schedules, client drivers or an unresponsive old host.

## 4. Quorum policy transition test

**Hypothesis.** Raising required standby ACKs from one to two cannot relax promotion evidence until B and C satisfy the stronger rule for earlier acknowledged WAL.

1. Keep three active voters and data nodes. On C call `pg_wal_replay_pause()`; let receipt and flush continue. Use `synchronous_commit=on` in the workload. Then delay C's physical replication with a bounded transport delay while keeping its walsender streaming. Verify C's **flush**, not only replay, trails A. Insert `old-rule` on A and record the successful reply and B's flush LSN.
2. Set `synchronous_node_count: 2` online. Observe requested and active `synchronous_standby_names`, participating walsender feedback, `/sync.quorum` and the flush watermark. Use a test-only stop point after the [PostgreSQL-setting call](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1084-L1091). After PostgreSQL accepts the setting and before `/sync` changes, have the test supervisor send `SIGKILL` only to the Patroni PID on A. Restart only Patroni with the same configuration and persisted control state. Do not send a signal to the service group or postmaster, use Patroni maintenance pause, or run the [normal shutdown path](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L2846-L2865), which can [stop PostgreSQL](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L2894-L2906). Verify supervisor behavior before the run.
3. Before, during and after the interruption, record `pg_postmaster_start_time()`, PostgreSQL timeline and the DCS leader-key owner. Record leader-key expiry or deletion as well as renewal. **Reject the run** if PostgreSQL restarted, the timeline changed, A lost and regained the key, another node acquired it, or C left the eligible set. **Success:** with three active nodes, `/sync` stays at the old evidence rule while C is below the admission watermark. After C catches up, `/sync.quorum` can move from `1` to `0`. Confirm the old marker exists after replay resumes. **Failure:** `/sync` relaxes before the stronger data rule covers the marker.
4. **Recover:** remove the delay, resume replay, restore the original node count and verify steady `/sync` before the next run.

**Limit:** this tests one strengthening transition on one configuration. It does not prove all resolver paths or infer visible standby data from flush.

## 5. Control membership and bootstrap test

**Hypothesis.** A control-only witness can receive the DCS log and become a voter without a PostgreSQL copy. Reconfiguring the DCS does not by itself admit a data standby or move the PostgreSQL primary.

1. Bring up W with `patroni_raft_controller`, empty control storage and the addresses of A, B and C as peers. Do not start PostgreSQL on W. Observe an add and verify the current member list, leader and control state. Pause at a controlled pre-commit membership boundary with an instrumented library in a separate run. Restart the processing DCS voter and compare the reported sets, commit/apply positions and subsequent leader election. Save the original dependency pin and instrumentation diff.
2. After A, B, C and W agree, stop C's agent and PostgreSQL. Use the documented remove operation for C's Raft address. Observe control voter membership separately from `/sync` and `synchronous_standby_names`. Verify the surviving voter set before the next change. Attempt direct removal of the current DCS leader in a separate fresh run and record refusal or an observed transfer. Do not interpret a PostgreSQL switchover as such a transfer.
3. Return C as a PostgreSQL-only member by omitting `raft.self_addr`. Reinitialize it from a retained physical backup or the built-in clone path. Observe backup/recovery LSN, timeline, streaming and later `/sync` eligibility. Confirm the DCS set contains only A, B and W.
4. **Success:** W votes without PostgreSQL; C receives current data without a DCS vote; separate control and data thresholds explain every observed change. After interrupted changes, require one converged history and voter set before continuing. **Failure:** a stale control set persists, incompatible control updates both succeed, or C becomes eligible without its required PostgreSQL state. An unhit interruption point gives no safety result.
5. **Recover:** restore retired members only after recording the final DCS and PostgreSQL histories. Recreate the disposable cluster if membership cannot converge; retain logs and both databases' histories for diagnosis.

**Limit:** runtime behavior of 0.3.15 is unknown. A passing run cannot establish safe reconfiguration for arbitrary partition, restart or leader removal schedules.
