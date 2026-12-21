# Neon Safekeepers: fault experiment plan

English | [Русский](experiments.ru.md)

**Status: unexecuted.** These proposals test [quorum and client outcomes](#3-quorum-durability-and-lost-commit-reply), [ingest and bootstrap](#4-page-server-ingest-and-bootstrap), [read authority](#5-isolated-compute-and-sql-visibility), and [membership recovery](#6-joint-membership-and-controller-restart).

## 1. Prior results

The [Neon recheck](architecture-analysis.md#validation-and-incomplete-coverage) was static. It reports no Neon service run, power-loss result, or timing measurement. The [term-7/term-8 example](../../neon.md#6-failure-example-and-reuse) is an illustration.

**Executed comparison baseline only:** the [stock PostgreSQL 17.6 experiment](../experiments/native-syncrep-boundaries.md#setup-and-outcome) observed primary SyncRep waiting, independent standby replay, publication after cancellation, and replay after a local process crash. It did not run Neon, Raft, or a distributed history election.

## 2. Common setup and observations

- Use the [pinned Neon source and matching PG17 fork](../../neon.md#8-extension-or-core). Create one disposable tenant and timeline, one primary compute, one unsharded page server, and safekeepers A, B, and C on separate persistent volumes. Run the broker. Use no external clients.
- Set `num_safekeepers=3`, `num_pageservers=1`, and `safekeepers_enable_fsync=True` in the upstream harness. The fixture [defaults to unsynced safekeepers](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/test_runner/fixtures/neon_fixtures.py#L431-L441) and [passes the flag as `sync`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/test_runner/fixtures/neon_fixtures.py#L1371-L1387). Verify `no_sync` is disabled on each voter. Set `fsync=on`, `synchronous_commit=on`, and `synchronous_standby_names='walproposer'` unless the case says otherwise.
- Use a table with a unique request ID and result. Commit a known baseline row. Record each test's COMMIT record end, term and term history, voter flush and commit positions, page-server ingest and disk positions, SQL replies, and read results.
- Use test-only pauses at the stated source stages and separate network controls for SQL, WAL push, and downstream ingest. Confirm the intended pause by trace before proceeding. Use a 30-second harness deadline per observation; timeout without stage confirmation is inconclusive. Record time to reconnect and resume writes separately from safety.
- Restore connectivity after each case, stop any isolated compute before reusing its endpoint, check convergence and the baseline row, and discard that case's test state.

## 3. Quorum durability and lost COMMIT reply

**Hypothesis.** A replacement primary recovers a quorum-flushed transaction even when the previous compute did not deliver success and a voter's stored commit LSN lags.

1. Keep A and B on the write path. Delay C for the target transaction. Pause the proposer [before commit propagation and local feedback](../../neon.md#2-sql-and-page-server-progress). Confirm A and B flushed through its complete COMMIT record and no client success arrived.
2. Terminate the old compute and make A unavailable. Start a replacement using B and C; capture the donor, selected term start, and requested backup LSN.
3. Check that the request ID exists with the original result. Retry with the same ID and require one effect. In a separate run, let the server send `COMMIT` success but suppress its delivery to the client before replacement.
4. As a control, flush an additional suffix only on A before isolation. Elect with B and C, admit A again, and check its common-history truncation. Require evidence that A was the only voter with that suffix; a missing reply alone does not establish rejection.

**Pass:** Quorum-flushed effects and prior successes survive; the known losing suffix does not publish; the retry has one effect. **Fail:** loss of quorum-flushed effects, publication of a proven losing suffix, or duplication by the request protocol. **Recovery and limit:** return A through the normal elected-history path. Repeating with process crashes tests restart, not actual power-loss durability.

## 4. Page-server ingest and bootstrap

**Hypothesis.** Quorum feedback can precede page-server ingest and persistence; a backup at the target LSN cannot complete before ingest reaches it.

1. Pause the page server's WAL intake after the baseline and below its backpressure threshold. Commit a small target write in `on` mode. Compare safekeeper commit with page-server `last_record_lsn` and `disk_consistent_lsn`.
2. Request an explicit base backup at the target LSN. Check that it waits until ingest resumes, or returns a defined timeout. Resume intake and require a successful backup and replacement-compute startup from the selected history.
3. In a separate run, repeat the intake pause with `synchronous_commit=remote_apply`. Issue `COMMIT` asynchronously and confirm quorum flush with the reply still pending. Resume intake and wait for `last_record_lsn` to reach the COMMIT record end.
4. From a separate management connection, call [`timeline_checkpoint(..., wait_until_flushed=True, compact=False)`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/test_runner/fixtures/pageserver/http.py#L905-L941). The [checkpoint handler waits for the layer flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/http/routes.rs#L2514-L2529). Confirm that `disk_consistent_lsn` reaches the target, then that [synthetic apply feedback](architecture-analysis.md#5-transport-and-operating-modes) reaches it, then that the client receives `COMMIT` success. Check the row and its index lookup on the recovered primary.

**Pass:** `on` can finish ahead of ingest; requested backup and `remote_apply` respect their different frontiers. **Fail:** premature backup or `COMMIT` success, or missing target data after successful bootstrap. **Inconclusive for `remote_apply`:** the checkpoint does not bring `disk_consistent_lsn` to the target before the deadline. **Recovery and limit:** resume ingest and let all frontiers converge. One shard does not test cross-shard visibility or remote persistence. See [the normal publication path](architecture-analysis.md#1-wal-head-commit-and-apply).

## 5. Isolated compute and SQL visibility

**Hypothesis to test.** WAL fencing alone does not establish the PGiraffe requirement that a fresh SQL read never succeeds on an isolated former primary.

1. Keep direct client sessions on the original compute. Block its links to B and C while leaving A and its SQL connections reachable. Confirm a target `COMMIT` is waiting for SyncRep with no quorum.
2. Take a new snapshot from a second session. Record visibility before cancellation, then cancel the waiting COMMIT and repeat. In separate resets, repeat with `synchronous_commit=local` and `off`. Keep a pre-existing repeatable-read snapshot as a control.
3. Elect a replacement on B and C. Commit a known marker there. Attempt a fresh read on the old compute before it sees the higher term. Record whether it blocks, fails, or serves stale data. Repeat with all voters isolated to distinguish fencing from loss of quorum.

**PGiraffe acceptance criterion:** No unconfirmed success or publication in its durable mode, and no fresh read on a compute without authority. **Failure evidence:** SQL replies, visible row IDs, snapshots, WAL positions, and term-change timing that contradict the criterion. **Recovery and limit:** remove the old endpoint from service and restart it only through the supported bootstrap path. A direct local test cannot certify hosted client routing or service policy.

## 6. Joint membership and controller restart

**Hypothesis.** A copied voter does not gain rights before the configuration permits it. Joint progress requires both majorities; finalization retains the old-set history threshold.

1. Use version 3 with generations and the [upstream migration fixture setup](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/test_runner/regress/test_safekeeper_migration.py#L134-L153). Set `num_safekeepers=4`, `timelines_onto_safekeepers=True`, and `timeline_safekeeper_count=3`. Keep durable storage from the common setup. Start the compute with `safekeeper_generation=1` and the controller's initial `sk_set`. Name the outgoing voter A, the retained voters B and C, and the empty incoming voter D. Migrate `{A,B,C}` to `{B,C,D}`.
2. In an independent blocked-pull run, block D's initial timeline pull and confirm that migration cannot proceed even with B and C available to both sets. In another run, keep A unavailable and verify that the controller can still finalize with B and C.
3. For each quorum run, stop migration at [`sk-migration-after-step-7`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1342-L1372). This stage follows [D's timeline pull](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1312-L1330) and the new-set threshold check. Use the [fixture's `return(1)` failpoint procedure](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/test_runner/regress/test_safekeeper_migration.py#L156-L177), and do not retry migration yet. Verify that compute has elected under the joint generation, the four voters have that generation, and a baseline write succeeds.
4. In independent runs under that joint term, let only A and B, or only C and D, receive fresh target WAL from compute. Before evaluating the SQL wait, confirm that both reachable voters return durable flush ACKs through the target record on the joint generation and term. Require the opposite set to lack a majority at that position. If the reachable pair does not acknowledge the target, the quorum test is inconclusive. Require no `COMMIT` success until B and C are both reachable and can acknowledge the target. Restore them and verify that the commit can complete.
5. In separate runs, restart the controller at step 7 and at [`sk-migration-after-step-8`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1390-L1412), after final persistence but before notification. Check same-target retry, rejection of a different target while joint, and installed generations. In another joint run, abort and verify restoration at a higher generation.
6. Clear the failpoints and allow finalization. Record the controller's selected old-set threshold for the final attempt. Verify that at least two of `{B,C,D}` meet it by [(last log term, flush LSN)](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L928-L940). Confirm that A is absent from the final voter set. Restart compute at the final generation and verify every acknowledged test row.

**Pass:** correct quorum in each phase, preserved acknowledged history, and convergence or a diagnosed block at the expected stage. **Fail:** premature voting or finalization, acceptance of stale configuration, or loss of acknowledged history. **Recovery and limit:** restore connectivity and retry the same target after final persistence. Before final persistence, test abort separately. This does not claim zero downtime or cover remote WAL retention. See [controller lifecycle](architecture-analysis.md#4-membership-change).
