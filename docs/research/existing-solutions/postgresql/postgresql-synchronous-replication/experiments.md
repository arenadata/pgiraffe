# PostgreSQL synchronous physical replication: experiments

English | [Русский](experiments.ru.md)

Prior runs establish publication boundaries on PostgreSQL 17.6 and 18.0. The proposed runs check acknowledgement cost, mode selection and operator-controlled promotion on the fixed baseline. No proposed run was executed for this dossier.

## 1. Prior executed checks

- [PostgreSQL 17.6 native SyncRep probe](../experiments/native-syncrep-boundaries.md#setup-and-outcome): `ANY 2 (b,c)` with only B present. B replayed a row before A's fresh snapshot could see it. Cancellation released A's wait. A later unanswered commit survived A's process crash and local restart without B. No election or power loss was tested.
- [PostgreSQL 18.0 publication check](../../../../reviews/commit-replication-recheck.md#publication-logical-output-and-a-dependent-write): A waited for a nonexistent standby. An asynchronous B and A's logical decoder exposed the write while A's ordinary query did not. Clearing the synchronous list released the wait. This was not an `ANY 1` latency test.
- Separate 18.0 checks observed [local recovery of an unanswered prepared rollback](../../../../reviews/commit-replication-recheck.md#unanswered-rollback-of-a-prepared-transaction), [physical residue without row visibility](../../../../reviews/commit-replication-recheck.md#physical-residue-after-crash), and [read-replay blocking](../../../../reviews/commit-replication-recheck.md#a-reader-can-block-the-replay-it-needs).

## 2. Planned latency baseline

**Hypothesis.** With identical physical streaming, waiting for a second durable copy changes commit latency and throughput compared with waiting for A alone.

**Configuration.** Three disposable PostgreSQL 18.0 servers A/B/C on matched durable storage, one per zone. Use `wal_level=replica`, `fsync=on`, `full_page_writes=on`, `hot_standby=on` on the standbys and `synchronous_standby_names='ANY 1 (b,c)'` on A. Use direct physical slots `b_slot` and `c_slot`, and stream to both from A. Record machine and disk types, zone round-trip times, build, effective settings and checkpoint statistics. Use a single benchmark host in A's zone. Initialize `bench` on A with `pgbench -i -s 100 bench` once. Save the initial database with [`pg_dump`](https://www.postgresql.org/docs/18/app-pgdump.html): `pg_dump -Fc -f bench.initial.dump bench`.

**Reset before each run.** After all benchmark clients disconnect, run `dropdb bench` and `createdb -T template0 bench` against A. Restore with [`pg_restore`](https://www.postgresql.org/docs/18/app-pgrestore.html): `PGOPTIONS='-c synchronous_commit=local' pg_restore --exit-on-error -d bench bench.initial.dump`. Use the same database owner and settings for each restore. Keep A, B and C running and keep both physical slots. After the restore succeeds, record `pg_current_wal_flush_lsn()` on A. Start warmup only after `pg_last_wal_replay_lsn()` on **both** standbys reaches that position on A's timeline. If either standby cannot catch up, fix replication before starting the trial. This resets the benchmark data while preserving the physical replication history.

**Steps and observations.** On A, run `pgbench -b simple-update -c 16 -j 4 -T 120 -P 10 -l bench` with `PGOPTIONS='-c synchronous_commit=local'`, then with `PGOPTIONS='-c synchronous_commit=on'`. Repeat for three pairs, with the order reversed in the second pair. Use the same mode for a 30-second warmup before each timed run. Sample receiver and sender positions and backend wait events once per second. Record commit mode, active synchronous names, TPS, p50/p95/p99 transaction latency, errors and standby flush lag. Include archived benchmark logs and discard no completed run without a reason.

**Criteria and recovery.** Accept a comparison only if both streams remain healthy, the workload completes without errors, and the active settings match the intended mode. Report the measured difference, including a result within run-to-run variation. A standby outage or a different active policy invalidates that run. Repeat the reset and catch-up check before retrying. This measures a workload and network configuration; it does not measure isolated `fsync` time or prove failover safety.

## 3. Planned flush-versus-replay check

**Hypothesis.** A flushed standby can release `on` while replay is paused. The same standby cannot release `remote_apply` until redo reaches the commit record.

**Configuration.** Use the same A/B/C build and settings. After replication catches up, stop C and wait for A to show only B. Create a logged table `proof(id integer primary key)` on A and wait for B to see it.

**Steps and observations.** Pause B with `pg_wal_replay_pause()` and confirm the pause using `pg_get_wal_replay_pause_state()`. On A insert key 1 with `synchronous_commit=on`, commit, and query `proof` on B in a fresh snapshot. In a separate A connection insert key 2 with `synchronous_commit=remote_apply` and commit. Observe `SyncRep`, B's flush and replay LSNs, client command status and visibility of each key. Resume B with `pg_wal_replay_resume()`.

**Criteria and recovery.** Key 1 must receive normal success before B resumes and remain invisible on B while paused. Key 2 must wait until B resumes and then receive success; a subsequent fresh snapshot on B must see both keys. A normal key 2 completion while B is paused and no other standby is eligible contradicts the hypothesis. Record any cancellation, configuration change or loss of B as an invalidating event. On timeout, resume replay first, verify the client outcome, then restart C and check catch-up. This checks replay acknowledgement, not read authority or elections.

## 4. Planned operator-controlled promotion check

**Hypothesis.** `ANY 1` protects a second copy, but a standby outside the successful acknowledgement set can lack the write.

**Configuration.** Use the reference topology and `synchronous_commit=on`. Create a logged `proof(id integer primary key)` table, let both standbys catch up, and stop C cleanly. Confirm that only B is eligible. Keep these disposable servers isolated from client routing outside the test.

**Steps and observations.** Commit `INSERT INTO proof VALUES (10)` on A and preserve the reply and A's subsequent flush sample. Verify B reaches that sample. Stop A with `pg_ctl stop -m immediate` and prevent its restart. With B still fenced from promotion, start C without access to A, B or any WAL archive. Record ancestry, last replay LSN and the result of a fresh read. Stop C again. Promote B only after verifying A remains fenced. Confirm B has key 10 and accepts and returns a fresh test write. For that write, first give B an eligible caught-up standby or deliberately use a recorded local-only session setting in the isolated test.

**Criteria and recovery.** B must preserve key 10. C should lack it under the specified schedule. If C has key 10, check the timing and WAL sources before interpreting the run. Loss of key 10 on B despite verified durable acknowledgement would contradict the hypothesis and requires preserved evidence. Do not reconnect A as a writer. Rebuild A and C from B or use the [rejoin procedure](admin-experience.md#3-recover-and-rejoin). This checks one managed schedule; it does not establish an election or a safe promotion rule for arbitrary failures.
