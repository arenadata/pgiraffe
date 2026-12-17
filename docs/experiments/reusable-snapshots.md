# One PostgreSQL image for several followers

**Research recommendation:** Generate one immutable image for each selected committed boundary that needs a rebuild. Give each recipient its own writable installation.
Keep the leader as the baseline donor. Require evidence before switching to a standby.
In [nine PostgreSQL 18.0 trials](#4-local-donor-comparison), four `pgbench` clients wrote to primary A with only standby B synchronous.
On one host, compare no backup, one `pg_basebackup -X stream -c fast -r 12M` from A and one from B, three trials each.
Over nine-second windows, moving the backup to B reduced A's mean CPU use from 17.84% to 13.09% of one core.
Both donors increased transaction p99 versus no backup. The donor ranges overlapped.
In a [separate local test](#reuse-experiment-with-replay-paused), B received row 2 while replay was paused after row 1.
Two private copies of B's streamed backup recovered both rows from bundled WAL before connecting to A.

```mermaid
flowchart LR
    A["Leader A"] ==>|Default source| I["One staged image"]
    B["Standby B"] -.->|Alternative after checks| I
    A -.->|Committed history and membership| V["Validate and seal at K"]
    I --> V
    V ==>|Private copy| C["C recovers"]
    V ==>|Private copy| D["D recovers"]
    W["Retained WAL"] ==> C
    W ==> D
```

Choose a [storage snapshot or an online backup](#1-can-a-storage-snapshot-replace-the-backup), then [prove coverage](#2-how-current-must-the-donor-be).
Compare [resource costs](#3-where-the-work-runs) and [measured donor load](#4-local-donor-comparison).
Separate [publication and installation](#5-one-generation-several-installations) from [delivery cost](#6-when-does-reuse-pay).
[Other systems](#7-what-existing-systems-reuse) support individual parts of this design. [Validation is still open](#8-decision-and-next-tests).

## 1. Can a storage snapshot replace the backup?

**Yes, if the storage system captures the whole cluster at one instant.** The word *snapshot* has three meanings here.

| Mechanism | What the recipient gets | What the recipient must still prove |
| --- | --- | --- |
| Frozen storage snapshot | Files from one instant, as after a crash | All volumes belong together. Recovery WAL exists. No rejected page survives. |
| `pg_basebackup` | Files copied over time, a backup label, and WAL with `-X stream` | Recovery can finish on the selected history. Extra WAL cannot bypass the replay limit. |
| Proposed Raft snapshot at entry K | A verified image plus the WAL and consensus evidence to reconstruct K | The recipient installed that generation durably, applied the correct membership and can continue from K. |

PostgreSQL documents [why a live recursive copy is unsafe](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L379-L389).
For example, the copier reads a table before an insert, then copies transaction status and control files after a later checkpoint.
Recovery can start too late to reconstruct the missing table change. Blocking new connections does not make the copy atomic.

With a [frozen snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L412-L429), copy from the immutable view while the donor continues working.
Include external `pg_wal` and every tablespace, [simultaneously across volumes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L431-L449).
An ordinary checkpoint can shorten recovery. It does not substitute for the freeze.
Without that capability, stop the donor for the copy or use PostgreSQL's online backup protocol.
Stopping one of the last two available voters in a three-voter group removes the majority.

**What storage does not solve.** A can [write a page before quorum commitment](../research/postgresql-internals/speculative-pages.md#4-what-survives-a-partition).
A perfect storage snapshot can preserve that page. Limiting replay does not remove it.
Also separate donor-local slots, connection settings and voter state before starting a clone.
Snapshot creation can be cheap while cross-zone export, reads and copy-on-write updates still consume resources.
No storage snapshot performance was measured here.

**Sources:** PostgreSQL 18.0 `backup.sgml` above, [physical state study](../research/postgresql-internals/speculative-pages.md) and [state transfer comparison](state-transfer.md#4-when-another-transfer-is-better).

## 2. How current must the donor be?

**The donor need not match the moving leader tip.** It must supply a compatible base. The remaining bytes can come from another verified source.
First distinguish the WAL [received and synced to disk](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/func.sgml#L29211-L29223) from the WAL [already replayed](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/func.sgml#L29230-L29241).
Neither value proves that a quorum selected the bytes.

**Proposal.** K identifies a committed consensus entry. W is the end of the last complete WAL record covered by K.
Keep the two positions separate because membership or term entries could share one WAL position.
For an online backup use the following tests, in order:

1. Verify the cluster identity, trusted starting files and continuous history. A matching LSN alone cannot distinguish competing histories.
2. Locate [redo start R and the reported backup endpoint E](../recovery/follower-bootstrap.md#4-what-the-backup-actually-covers).
   On A, require the [matching end record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L2111-L2134).
   On B, PostgreSQL [uses the copied control file's minimum recovery point](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L983-L997).
   The [reported endpoint can advance after that file was copied](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9237-L9257).
3. For the first design require `W >= E` on the same verified history. Prefer selecting K **after** backup stop.
   If a fixed K predates E, use an earlier image. A replay limit cannot move files backward.
   A raw storage snapshot has no equivalent online backup end record. It needs separate evidence covering all captured changes and crash recovery.
4. Verify WAL from R through W, the included entry's term and membership at K. Preserve the continuation after K.
   Recover in isolation. Require PostgreSQL consistency and completed replay through W before acknowledging installation.
   Do not roll back a recipient's newer durable commitment or overwrite its vote.

**Examples.** B replayed through 100. Its backup ends at 90. K covers 140.
If the base is trusted and the selected WAL from R through 140 is available, B need not reach 140 first.
Conversely, an image from A ending at 130 fails if the new history branched at 110, even if it now reaches 170.
These numbers illustrate record boundaries, not measured LSNs.

**Why a recovery setting is insufficient.** PostgreSQL [tests an inclusive target after applying a record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1827-L1837).
The [comparison uses the record start](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L2781-L2795):

```c
	if (recoveryTarget == RECOVERY_TARGET_LSN &&
		recoveryTargetInclusive &&
		record->ReadRecPtr >= recoveryTargetLSN)
```

An inclusive target set to W can therefore apply the next record. Require a [check before redo](../reviews/commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo) for every source and after restart.
Installation at K is separate from fresh reads, voting and promotion.

**Read contract.** [The Raft paper, §8, page 13](https://raft.github.io/raft.pdf#page=13) routes all client requests to the leader.
For log-free linearizable reads, the leader first commits an entry in its term and checks its authority with a majority.
By contrast, etcd Raft lets a [follower forward a read-index request and receive the result](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1756-L1769).
For this project, a fresh follower read would still need local application through that request's index before a new snapshot.
An isolated replica can serve only explicitly stale reads of proven committed state. An installed historical image alone does not authorize service.

**Sources:** PostgreSQL `func.sgml`, `xlog.c`, `xlogrecovery.c`, [follower bootstrap](../recovery/follower-bootstrap.md) and [commit review](../reviews/commit-replication-review.md).

## 3. Where the work runs

The [two streams](state-transfer.md#2-the-two-streams) carry files and WAL separately. Moving them to B changes which host does the work.

| Cost | Backup from A | Backup from B |
| --- | --- | --- |
| Dirty pages | A requests a checkpoint. A new redo boundary can [trigger more full-page images](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xloginsert.c#L604-L623). | B requests a restartpoint. It can [skip one without a newer checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L7682-L7698). An older R can increase WAL transfer and replay. |
| Database scan | A [reads files directly with `pg_pread`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L2116-L2124). | B runs the same scan alongside replay. Neither scan uses the normal PostgreSQL shared-buffer read path. OS cache hits can hide device reads. |
| Checksums | A [checks eligible pages](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L2000-L2015) and [feeds the same buffer into the manifest checksum](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L1779-L1785). | B pays those costs. A still handles transactions and supplies B with workload WAL. |
| WAL service | A [tries WAL buffers before files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3318-L3336). | B [cannot use that buffer path in recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L1751-L1762). Its file reads can still hit the OS cache. |

PostgreSQL [places server compression before the rate limiter in the data path](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L1034-L1051).
The [limiter charges the lengths it receives](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup_throttle.c#L107-L125).
Thus a 30 MiB/s limit could allow 90 MiB/s of input at 3:1 compression. It does not bound checkpoint writes or [parallel WAL traffic](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L595-L598).
The backup client pays for [plain-format decompression](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L1261-L1273), output writes and synchronization.

**Inference:** A lightly loaded CPU on B does not prove spare storage capacity. If A waits for B's flush, slowing B can increase A's commit latency.
When the same host also distributes the sealed image, include its separate delivery reads and network traffic.

**Sources:** PostgreSQL 18.0 `xloginsert.c`, `xlog.c`, `basebackup.c`, `walsender.c`, `basebackup_throttle.c`, `pg_basebackup.sgml` and `pg_basebackup.c`.

## 4. Local donor comparison

**Measured on stock PostgreSQL 18.0.** A was the primary. B was the only synchronous standby.
Four clients ran the built-in `pgbench` read/write transaction for 12 seconds. Two seconds in, start one streamed backup or leave the workload alone.
The [procedure below](#reproduction-and-limitations) used three trials per condition on one host. It did not time multiple concurrent rebuilds.
Each row below averages three nine-second measurement windows. CPU is percent of one logical CPU, not the whole machine.
Writes are Linux process-attributed storage writes in MiB/s. The last columns count bytes read through system calls, including cached reads.

| Donor | A CPU | B CPU | A writes | B writes | A read MiB/s | B read MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 12.06% | 3.81% | 2.59 | 3.82 | 1.14 | 2.60 |
| A | 17.84% | 5.18% | 4.97 | 7.50 | 9.90 | 2.63 |
| B | 13.09% | 7.03% | 2.52 | 3.78 | 1.11 | 13.28 |

The next table gives medians of the three run values. Ranges show the smallest and largest transaction p99.
The latency sample covers a **whole transaction**, not just `COMMIT`. Feedback lag is not time to finish catch-up.

| Donor | TPS | Transaction p99, ms (range) | Copy, s | B flush lag p99, ms | B replay lag p99, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 160.8 | 56.91 (52.93–60.50) | — | 11.11 | 14.14 |
| A | 148.1 | 70.97 (67.20–72.06) | 8.58 | 103.09 | 103.09 |
| B | 152.9 | 67.04 (65.96–75.11) | 8.02 | 13.94 | 23.45 |

**Interpretation.** B had lower CPU use than A before the backup, but higher attributed writes.
Moving the scan to B kept A near its baseline CPU and write rates. B's mean CPU rose from 3.81% to 7.03%.
The slowest single p99 occurred with B as donor. The results justify testing offload, not choosing it by default.
The extra writes with A could reflect the fast checkpoint and WAL switches. This experiment did not isolate their effects.

### Reproduction and limitations

Use fresh A and B clusters for each trial. The trial order was none/A/B, B/none/A, A/B/none.
The build used PostgreSQL `REL_18_0` (`3d6a828938a5fa0444275d3d2f67b64ec3199eb7`), `CFLAGS=-O2`, `--without-icu` and `--without-readline`.
All processes shared one Linux aarch64 host and storage. Use private Unix sockets, no TCP, database `postgres` and `PGOPTIONS='-c synchronous_commit=on'`.
Initialize A with `initdb -D A --no-locale -A trust` in a private directory. Use port 55431.
Each cluster used 96 MiB shared buffers, checksums, `fsync`, full-page writes and `synchronous_commit=on`. Autovacuum was off.
Set `min_wal_size=32MB`, `max_wal_size=192MB` and `wal_receiver_status_interval=1s` on A before the initial copy.
Run `pgbench -p 55431 -i -s 3` before copying A to B. The initial database size was 54,818,495 bytes.
Run `pg_basebackup -p 55431 -D B -X stream -c fast --no-estimate-size -s 1` for every trial, including the no-backup baseline.
Create `B/standby.signal`. Start B on port 55432 with `primary_conninfo` pointing to A's socket and port, with `application_name=B`.
Reload A with `synchronous_standby_names='FIRST 1 ("B")'`. Wait for B to report `streaming` and `sync` before starting the timer.

```sh
pgbench -p 55431 -n -c 4 -j 1 -T 12 -M prepared --random-seed=42 -l
# In a second session at two seconds, use 55431 for A or 55432 for B.
# Skip this command for the baseline. Use a new destination for each copy.
pg_basebackup -p "$donor_port" -D "$stage" -X stream -c fast --no-estimate-size -s 1 -r 12M
```

Start the measurement window two seconds after launching `pgbench`. Use the next nine seconds, including the start but excluding the end.
Divide logged completions by actual elapsed seconds for TPS. The 12-second `pgbench` summary uses a different interval.
Sort whole-transaction latencies for those completions. Select rank `ceil(0.99 × count)` starting at one for p99.
Four closed-loop clients performed different transaction counts as latency changed.
Sample B's `flush_lag` and `replay_lag` from A's `pg_stat_replication` every 50 ms. Use nearest-rank p99 for each non-null series.
All 1,620 samples showed only B selected for synchronous replication.
All six backups finished inside the window and passed `pg_verifybackup` afterward. No transaction failed.
Copy time includes synchronization but excludes verification. The window includes some time after the copy.

At each window boundary, sample `/proc` for each postmaster and its children. Include CPU time for children already collected by their parent.
Divide the change in user plus system CPU seconds by elapsed seconds and multiply by 100.
Divide `write_bytes` and `rchar` changes by elapsed seconds and 1,048,576 to obtain MiB/s.
They exclude clients and backup destination writes. Attributed storage reads were near zero in most runs, consistent with a warm cache.
These results cannot establish typical spare capacity, cold-storage performance, cross-zone cost or Raft commit latency.

**Sources:** Local nine-trial PostgreSQL 18.0 experiment above. Run records in trial order follow. Values are rounded.

```text
donor  TPS    p99_ms  copy_s  CPU_A  CPU_B  write_A  write_B
none   154.3   60.50    -     13.53   4.43    2.48     3.74
A      150.2   67.20   8.66   16.32   4.89    5.01     7.53
B      152.8   67.04   8.02   13.10   5.89    2.51     3.77
B      152.9   65.96   8.10   14.20   7.99    2.53     3.79
none   160.8   56.91    -     12.33   3.89    2.58     3.81
A      148.1   70.97   8.58   16.44   4.55    4.98     7.53
A      138.9   72.06   8.56   20.76   6.11    4.93     7.45
B      155.0   75.11   7.88   11.98   7.21    2.51     3.77
none   170.4   52.93    -     10.33   3.11    2.71     3.91
```

## 5. One generation, several installations

**Proposed lifecycle.** A generation is the immutable set of files, recovery WAL, manifest and evidence for K.
One producer finishes a generation before consumers use it. Multiple consumers then transfer identical data independently.
Do not generate an image for every commit. Generate one when replay alone cannot repair a follower economically and no retained generation suffices.

1. **Capture.** Reserve WAL through handoff. Write into a new private directory. Exclude backup connections from synchronous selection.
   In the [PostgreSQL 18.0 wildcard test](state-transfer.md#3-a-backup-connection-can-release-a-waiting-commit), A had no standby and `synchronous_standby_names='*'`.
   A temporary-slot `-X stream` backup released a waiting `synchronous_commit=on` insert while files were still transferring.
2. **Seal.** Verify the image and [history](#2-how-current-must-the-donor-be). Record the manifest digest, WAL range, group, K, W, term and configuration.
   Publish only a complete durable generation. After a leadership change, recheck ancestry and retention. Never join partial images from two donors.
3. **Distribute.** Give each recipient a generation identifier and track its progress. Retry immutable files only against the same digest.
   A remote host still needs file transport. `pg_combinebackup` works on accessible files, not a remote PostgreSQL connection.
4. **Install.** Verify a private writable copy. Configure the recipient's identity, upstream and retention independently.
   Recover with guarded replay. Persist installation across all volumes before allowing the member to report progress. Do not equate file receipt with a vote.
5. **Retire.** Stop new transfers before deletion. Keep each active consumer's WAL bridge until it confirms another continuous path.
   Bound each transfer by time and retained bytes. If a slow consumer exceeds its budget, stop that transfer and choose a newer image.
   Never remove the only recovery path for an acknowledged prefix.

### Native local staging

PostgreSQL's own test [uses one full backup as input to `pg_combinebackup`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_combinebackup/t/004_manifest.pl#L25-L53) and [verifies the resulting directory](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_combinebackup/t/004_manifest.pl#L59-L71).
No incremental chain is necessary for this use. The example assumes no external tablespaces, normal WAL directories, configured connections and separate WAL retention.

```sh
# Capture once. Keep the verified source outside all live data directories.
pg_basebackup -D "$base" -Fp -X stream --checkpoint=spread --no-estimate-size
pg_verifybackup "$base"

# Repeat for each new private destination after the history check.
pg_combinebackup --copy -o "$stage" "$base"
pg_verifybackup "$stage"
```

Stop on any error. Never start the sealed source itself. Use [independent clones where supported](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_combinebackup.sgml#L170-L189).
Do not use [hard links](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_combinebackup.sgml#L89-L102) for independent running servers.
With external tablespaces, [map each output separately](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_combinebackup/pg_combinebackup.c#L1312-L1348).
Also isolate paths created later: [tablespace redo uses the logged path](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/commands/tablespace.c#L1518-L1524).

### Reuse experiment with replay paused

**Observed on PostgreSQL 18.0.** This functional test used the same build as the [donor comparison](#reproduction-and-limitations), without `pgbench`.
Six instances used private Unix sockets on one host. Ports 54371 through 54376 corresponded to A through F.
Initialize A with `initdb -D a --no-locale -A trust` in a private directory. Disable TCP and set `wal_keep_size=128MB`.
Use database `postgres`. No external tablespaces, archive, Raft gate or cross-zone network participated.
For each source use `pg_basebackup -p "$port" -D "$base" -X stream --checkpoint=fast --no-estimate-size`, then `pg_verifybackup "$base"`.
Unlike the proposed capture command above, this test used fast checkpoints.

1. On A, run `CREATE TABLE demo(i int PRIMARY KEY); INSERT INTO demo VALUES (1);`.
   Capture one primary backup. Copy its directory to B. Create `standby.signal` and set `primary_conninfo` to A with `application_name=b`.
2. Start B. Run `CHECKPOINT` on A and save `pg_current_wal_flush_lsn()`. Wait until B's `pg_last_wal_replay_lsn()` reaches that position.
   Set `synchronous_standby_names='b'` on A, reload and confirm `sync_state='sync'` for `b`.
   Request a [replay pause and wait for `paused`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/func.sgml#L29368-L29382).
3. On A, run `SET synchronous_commit=on; INSERT INTO demo VALUES (2);`. A returned success and showed two rows.
   On B, `SELECT pg_last_wal_receive_lsn(), pg_last_wal_replay_lsn(), count(*) FROM demo` returned `0/3004BE0|0/30000F8|1`.
   B still showed one row. [WAL reception continues during a pause](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/func.sgml#L29417-L29423).
4. Take one verified backup from B. Then run `INSERT INTO demo VALUES (3)` on A and `SELECT pg_wal_replay_resume()` on B.
5. Use `pg_combinebackup --copy -o "$stage" "$base"` for C and D from A's backup, then E and F from B's.
   Run `pg_verifybackup "$stage"` before modifying each copy. Add `standby.signal` and append `primary_conninfo=''` to `postgresql.auto.conf`.
6. Start each recipient and confirm `SHOW primary_conninfo` is empty. Run `SELECT pg_is_in_recovery(), pg_last_wal_replay_lsn(), array_agg(i ORDER BY i) FROM demo`.
   Record that first query before connecting the recipient to A. These are sample positions, not guaranteed final replay limits.
   Set `primary_conninfo` to A with a distinct application name, reload and wait for three rows while still in recovery.
   Check the ordered values again. Reverify both source directories after both pairs finish.

| Single source generation | Independent outputs | Before live streaming | After catch-up |
| --- | --- | --- | --- |
| A before row 2 | C and D | Both showed `{1}` at `0/3000000` | Both showed `{1,2,3}` |
| B while replay was paused | E and F | Both showed `{1,2}` at `0/3004BE0` | Both showed `{1,2,3}` |

Both original backups still passed verification after all four recipients started.
In a first run, B's copied connection settings let E and F fetch row 3 immediately. Clearing those settings isolated local replay.
The corrected run shows why a standby's visible rows do not define its backup's maximum replay position.
The bundled WAL advanced both recipients beyond B's paused SQL view. This verifies physical reuse, not a Raft boundary.

**Sources:** Local reuse experiment, `func.sgml`, `004_manifest.pl`, `pg_combinebackup.sgml`, `pg_combinebackup.c`, `tablespace.c`, [state transfer](state-transfer.md#5-installation-and-selection) and [the bootstrap proposal](../decisions/follower-bootstrap.md).

## 6. When does reuse pay?

**Illustrative model, not benchmark data.** Let N recipients each need an image of size S.
Let D be the aggregate live donor transfer rate. Let F be the aggregate distribution rate from a separate staging store.
Assume equal sharing, no compression, no overlap between generation and delivery, and no competing WAL traffic on those links.

| Route | Live image work | Time until all image transfers finish | Total image bytes sent |
| --- | --- | --- | --- |
| N independent live copies | N scans | `N × S / D` | `N × S` |
| Generate once, then distribute | One scan | `S / D + N × S / F` | `(N + 1) × S` if staging is remote |
| Reuse an existing generation | None now | `N × S / F` | `N × S` now |

With a separate staging host, a new staged image beats direct delivery on elapsed copy time only if `F > N × D / (N − 1)` for `N > 1`.
Staging on the leader avoids the extra network hop but keeps fan-out reads and egress there. It adds a local write.
With a fixed network bottleneck, reuse can reduce live database work without reducing delivery time.

For S = 1 TiB, D = 512 MiB/s and F = 1,024 MiB/s, two recipients break even at 4,096 seconds.
Five take 10,240 seconds directly or 7,168 seconds through fresh staging. One takes 2,048 seconds directly or 3,072 seconds through fresh staging.
Five recipients here means extra learners or a larger deployment, not five unavailable members of a three-voter cluster.

**Age penalty.** At replay start, measure L bytes of unapplied WAL. For sustained replay rate r and incoming rate w, add `L / (r − w)` when `r > w`.
An older image with 80 GiB more WAL costs another 512 seconds at 200 MiB/s replay and 40 MiB/s generation.
Choose the older image only if its time savings justify that cost and retention remains safe.
If `r <= w`, the model predicts no catch-up. Do not count WAL already transferred in parallel as a second network download.
Track time to the **first** restored voter separately. If only A and B remain, restoring C can be more urgent than finishing the batch.

**Sources:** Derived from the assumptions above and the [bootstrap catch-up model](../recovery/follower-bootstrap.md#7-failure-tests-and-costs).

## 7. What existing systems reuse

| System | Evidence | Limit for this design |
| --- | --- | --- |
| BiHA | **Vendor documentation:** [add nodes one at a time](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-ADDING-FOLLOWER). Wait for the previous node to leave `CSTATE_FORMING`. | This describes provisioning, not a limit on simultaneous WAL catch-up or proof of shared image caching. |
| Neon | **Source:** the [optional compute cache excludes replica requests](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L2748-L2772). The handler [copies a hit or generates an archive](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2739-L2774). | The [ordinary startup image omits normal relation data](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/basebackup.rs#L434-L447). A [WAL donor separately guards against overlapping removal holds](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L401). |
| PolarDB | **Source:** the remote helper [recreates a staging directory and runs a backup](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L718-L729), then [copies the archives to one learner](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L732-L741). | Temporary staging does not prove reuse. Concurrent commands need separate paths or coordination. |
| etcd Raft | **Library source:** `MemoryStorage` [saves a generation](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/storage.go#L239-L263) and [clones it on retrieval](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/storage.go#L208-L214). [Progress belongs to the individual peer](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/tracker/progress.go#L68-L77). | Reuse the generation and separate recipient progress. Do not infer that a database image should fit in memory. |

**Sources:** Enterprise 18 setup manual and pinned source ranges above; [BiHA](../research/existing-solutions/biha.md), [Neon](../research/existing-solutions/neon.md), [PolarDB](../research/existing-solutions/polardb.md) and [etcd snapshot handoff](../recovery/follower-bootstrap.md#etcd-raft-reconnect-a-snapshot-to-a-retained-log).

## 8. Decision and next tests

**Keep reuse and donor selection independent.** A can generate one image without B ever serving a backup.
For a fixed boundary, first check for an existing compatible generation. Otherwise compare generating a new one against [replay and rewind](../recovery/follower-bootstrap.md#2-find-the-first-missing-byte).
Use B only if it passes the same history checks and reduces the measured bottleneck without harming the surviving majority.
If neither source passes, remain isolated. A partial installation cannot restore a lost quorum.

| Test | Acceptance condition |
| --- | --- |
| Model concurrent writes, failover before and after E, a reused timeline number and a membership change in TLA+ | No installed image contains rejected state. No vote or acknowledged decision disappears. Each recovered prefix reconnects to its selected suffix. |
| Crash during publication, tablespace activation or recipient restart | Only complete generations enter service. The recipient retains its own election state. |
| Lose the archive, invalidate one slot and delay a second consumer | Each consumer either has continuous WAL or stops. One expired transfer cannot remove another transfer's required bytes. |
| Rebuild several learners across zones with a working set larger than RAM | Compare direct copies, one staged image and a storage clone. Measure time to first redundancy, time to all recipients, storage queueing, retained WAL and p99 commit latency. |
| Saturate B while A needs its durable vote | Back off image work before it breaches the agreed commit latency budget. Compare both flush and apply waits. |

These are proposed tests. No donor priority, admission threshold, storage backend or Raft log representation is final.

**Sources:** [The rejoin policy](../decisions/former-primary-rejoin.md), [the bootstrap proposal](../decisions/follower-bootstrap.md), [bootstrap failure cases](../recovery/follower-bootstrap.md#7-failure-tests-and-costs) and [research requirements](../architecture/replication-reliability.md#7-agreed-research-scope).
