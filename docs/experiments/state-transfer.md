# Follower state transfer: what to reuse from PostgreSQL 18

**Recommendation for testing:** Keep `pg_basebackup -X stream` for a fresh online copy. Do not copy BiHA's entire operating policy.
Reuse [a verified image or existing state](#4-when-another-transfer-is-better) when that reduces work on the surviving voters.
Replacing the client alone does not remove [the server checkpoint or backup WAL](#2-the-two-streams).

```mermaid
flowchart LR
    A["A: leader"] -.->|Selected history and commit evidence| C["C: isolated learner"]
    B["B: qualified standby or A"] ==>|Image and parallel WAL| C
    D["Verified repository"] ==>|Alternative image and WAL| C
    C --> V["Verify files, recover and match history"]
    V --> L["Catch up"]
    L -.->|Separate membership decision| M["Voter"]
```

[BiHA](#1-what-biha-actually-runs) supplies the operational baseline.
In a [local PostgreSQL 18.0 test](#3-a-backup-connection-can-release-a-waiting-commit), a primary with `synchronous_standby_names='*'` had no standby.
One insert waited for synchronous flush. A temporary-slot `pg_basebackup -X stream` released it before the image was complete.
The [installation proposal](#5-installation-and-selection) separates file transfer, read readiness and voting.
These tests extend the [follower bootstrap study](../recovery/follower-bootstrap.md). They do not establish that the [proposal](../decisions/follower-bootstrap.md) meets its acceptance criteria.
The [donor benchmark](reusable-snapshots.md#4-local-donor-comparison) used four `pgbench` clients and one named synchronous standby on one PostgreSQL 18.0 host.
It compared no backup with one streamed backup from each donor in separate runs, three trials per condition.
The [reuse test](reusable-snapshots.md#reuse-experiment-with-replay-paused) started two private copies per backup, first without streaming and then connected to A.

## 1. What BiHA actually runs

### Existing follower that stopped making progress

**BiHA uses [physical WAL streaming and replay](https://postgrespro.com/docs/enterprise/18/biha-architecture) for ordinary catch-up.**
If C has received WAL but has not applied it, C can replay those local records.
If C disconnected, it needs the missing WAL from its upstream, not another copy of the database.
[Replication slots](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-POSTGRES-CONFIGURATION) help retain WAL, subject to configured limits.
With [cascading replication](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURING-CASCADING-REPLICATION), C can try another upstream when WAL stops arriving.

**If no source has a required segment**, streaming alone cannot bridge the gap.
The [documented recovery path](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RECOVERY) permits restoring a usable backup, synchronizing it and converting the standby.
The documentation does not describe an automatic switch to `pg_basebackup` when retention runs out.
[Divergence after failover](../research/existing-solutions/biha.md#6-repair-and-restore) is a separate problem. Optional `pg_rewind` repairs a different history, not ordinary lag.

### New follower with an empty data directory

**Vendor documentation, Postgres Pro Enterprise 18.** The [node-add manual](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD) lists these methods:

| Method | Documented arguments |
| --- | --- |
| `pg_basebackup` (default) | `--slot=SLOT_NAME --wal-method=stream --checkpoint=fast` |
| `pg_probackup` | `--stream --slot=SLOT_NAME` |

The [setup procedure](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-ADDING-FOLLOWER) copies the leader into an absent or empty data directory.
The wrapper updates configuration and access rules. These are provisioning choices, not requirements of the physical transfer.
The [conversion path](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD-CONVERT-STANDBY) also accepts an existing stopped streaming replica.
The [restore procedure](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RECOVERY) first synchronizes it with the leader.
Neither procedure establishes that an interrupted image transfer resumes or that a slot constitutes consensus membership.
No matching BiHA implementation source was available. The [wildcard test](#3-a-backup-connection-can-release-a-waiting-commit) used an upstream PostgreSQL primary without a standby.

**Sources:** Enterprise 18 `bihactl`, cluster setup and administration manuals above; [BiHA study](../research/existing-solutions/biha.md#6-repair-and-restore).

## 2. The two streams

**Verified PostgreSQL 18.0 behavior.** The executable is a replication client. The server constructs the backup.
For plain output with `-X stream`, two connections serve different purposes:

1. **Start the image.** The server [starts backup mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L268-L273).
   It returns [the start LSN, timeline and tablespace inventory](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L3191-L3205).
2. **Collect WAL concurrently.** The client [rounds down to the containing segment and connects again](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L631-L649).
   Budget [two replication connections](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L393-L399).
   A [temporary slot is the default](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L608-L625). A named slot can cover the gap until C connects to that same upstream.
3. **Copy the image.** The first connection carries [archive boundaries](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L3241-L3256) and [manifest and data frames](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L3281-L3313).
   The server [omits slot contents](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L151-L165) and [sends `pg_control` last among the data files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L341-L361).
   Do not assume it excludes custom voter files. [Other files normally enter the archive](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L3341-L3352).
4. **Finish and persist.** The server [stops backup mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L395-L399) and [returns the end position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L3340-L3344).
   With normal synchronization, the client [syncs files before renaming the manifest](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L2304-L2346).
   That finishes a backup, not [installation](#5-installation-and-selection).

### Which costs are intrinsic?

| Effect | Mechanism | Consequence for A and B |
| --- | --- | --- |
| Checkpoint and full-page images | PostgreSQL [interlocks backup start with WAL insertion to repair torn pages](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8871-L8891). It [requests and waits for a checkpoint or restartpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8941-L8953). | A fast checkpoint concentrates I/O. [Spread is the upstream default](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L500-L505). An extra checkpoint can increase full-page image traffic on a write-heavy primary. Measure it. |
| Primary WAL and archive work | A [requests a switch at start](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8923-L8928), then [writes a backup-end record, requests another switch and creates backup history](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9297-L9326). | `-X stream` and `-X fetch` [disable the archive completion wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L1915-L1921). This does not prevent archive backlog. |
| Standby donor | B [needs full-page writes on A, cannot force the final switch and fails the backup on promotion](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L81-L112). B uses [a different endpoint](../recovery/follower-bootstrap.md#4-what-the-backup-actually-covers). | Avoid A's backup-induced checkpoint and switches. B still serves the scan and WAL. If B is the only other voter, its storage latency matters to A. |
| Size estimate and rate | [`--no-estimate-size` skips the preliminary directory walk](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L718-L732). [`--max-rate` limits image traffic but not parallel WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L586-L598). | Skip the estimate if no progress total is needed. Budget WAL separately. Slowing the copy extends the WAL collection interval. |
| Local settings and cleanup | [`-R` writes signal and upstream settings](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L232-L245). [Tablespaces default to source paths](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L986-L993). [Failure cleanup treats tablespaces separately](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L237-L280). | Stage every path separately. Configure C's actual upstream after verification. Preserving partial files is not a resume protocol. |

**Would a custom client help?** A direct `BASE_BACKUP` client would use the same server path.
Even the SQL functions [start](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogfuncs.c#L94-L100) and [stop](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogfuncs.c#L138-L150) the same backup machinery.
A different copier could change compression, transport or retry behavior. It would still need a recoverable image, correct file selection and continuous WAL.
Prefer retrying immutable repository objects over joining partial files from two live backups.

**Sources:** PostgreSQL 18.0 `protocol.sgml`, `pg_basebackup.sgml`, `pg_basebackup.c`, `basebackup.c`, `xlog.c` and `xlogfuncs.c`, linked above.

## 3. A backup connection can release a waiting commit

**Observed on stock PostgreSQL 18.0.** With `synchronous_standby_names='*'`, no standby and one waiting writer, starting a backup released the writer.
The image was still incomplete. This is a configuration interaction, not a demonstrated BiHA or Raft failure.

### Reproduction

The test used upstream PostgreSQL 18.0 (`REL_18_0`, `3d6a828938a5fa0444275d3d2f67b64ec3199eb7`), built with `-O0 --without-icu --without-readline --without-zlib`.
All processes used private Unix sockets on one Linux host. The server used 16 MiB WAL segments.
The following steps describe the original run order. LSNs and archive retry counts can differ on another run.

1. Initialize A with `initdb -D a --no-locale -A trust` in a private directory. Disable TCP and use socket port 54931.
   Set `synchronous_standby_names='*'`, `archive_mode=on` and `archive_command='/bin/false'` to simulate an unavailable archive.
   Use `PGOPTIONS='-c synchronous_commit=local'` for setup. Run `CREATE TABLE t AS SELECT 1 AS id;` in `postgres`.
2. Run the [two slot controls and standby copy](#slot-and-standby-controls) below. Stop B and A. Restart only A.
3. Restore `synchronous_standby_names='*'` with `ALTER SYSTEM`, reload and confirm the setting.
   Confirm `SELECT count(*) FROM pg_stat_replication` returns zero. Keep A idle except for the writer, monitor and backup.

### Waiting writer

1. Start `psql -XAtq -v ON_ERROR_STOP=1 -c 'SET synchronous_commit=on; INSERT INTO t VALUES (2)'` in a separate process.
   Poll `pg_stat_activity` every 50 ms for up to five seconds. Require exactly one `wait_event='SyncRep'` before continuing.
2. Run `pg_basebackup -D f -X stream -c fast --no-estimate-size -r 3M -s 1` against A with an absent destination.
   Use the default temporary slot. Allow 20 seconds for the writer to exit.
3. Record the writer's exit code and standard error. Check that the copy is running, query both views and check for `f/backup_manifest`.

```sql
SELECT application_name, state, sync_state, flush_lsn, replay_lsn
FROM pg_stat_replication;
SELECT phase FROM pg_stat_progress_basebackup;
```

```text
pg_basebackup|backup|async||
pg_basebackup|streaming|sync|0/6000000|
streaming database files
```

The writer exited successfully without a warning. The final manifest was absent. The completed copy later passed `pg_verifybackup f`.
After shutdown, `pg_waldump -p a/pg_wal -s 0/5000000 -e 0/6000000 -r Transaction` showed one commit at `0/05001F68`.
`f/backup_label` started at `0/6000028` in segment 6.
The WAL connection did not have to transfer the earlier commit record to report `0/6000000`.
The test did not interrupt the copy or demonstrate lost data.

### Why the observation matters

The client [passes the rounded starting position to its WAL receiver](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/pg_basebackup.c#L549-L566).
The receiver [initializes its feedback position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/receivelog.c#L521-L525):

```c
	lastFlushPosition = stream->startpos;
```

It [reports flush with a slot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/receivelog.c#L467-L488) but [never reports application](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_basebackup/receivelog.c#L342-L351).
The primary [matches the wildcard](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L866-L889), [accepts a streaming candidate with valid flush](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L792-L806) and [wakes flush and apply waiters separately](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L556-L565).
This connection cannot provide a replay acknowledgement for `remote_apply`.

### Slot and standby controls

Before the [waiting-writer test](#waiting-writer), run these commands sequentially on A with the same wildcard and failed archive.
No standby or waiting insert was present. The controls measured sender eligibility, not how long a writer waited.

```sh
pg_basebackup -p 54931 -D c -X stream -c fast --no-estimate-size -r 4M -s 1
pg_verifybackup c
pg_basebackup -p 54931 -D d -X stream -c fast --no-estimate-size -r 4M -s 1 --no-slot
pg_verifybackup d
```

During each copy, poll the `streaming` row in `pg_stat_replication` and count temporary slots in `pg_replication_slots` every 100 ms.
Take the first synchronous sample or a streaming sample after 25 intervals. After verification, inspect slots and `pg_stat_archiver`.

| Copy | `sync_state` | Flush / replay LSN present | Temporary slots during copy | Slots after | Cumulative archives successful / failed |
| --- | --- | --- | ---: | ---: | ---: |
| c, default slot | `sync` | yes / no | 1 | 0 | 0 / 4 |
| d, `--no-slot` | `async` | no / no | 0 | 0 | 0 / 10 |

Both backups passed verification. Next, set `synchronous_standby_names=''` on A with `ALTER SYSTEM` and reload.
Run `pg_basebackup -p 54931 -D b -X stream -R -c fast`. Start B on port 54932.
On B, `SELECT pg_is_in_recovery(), count(*) FROM t` returned `t|1`.
Run `pg_basebackup -p 54932 -D e -X stream -c fast --no-estimate-size` and `pg_verifybackup e`.
Verification succeeded. The labels identified A's copy `c` as `primary` and B's copy `e` as `standby`.
These local tests did not measure cross-zone performance or exercise a Raft implementation.

**Design consequence:** Preserve retention. Do not use `--no-slot` as the general fix.
For conventional synchronous replication, explicitly select the intended standbys and exclude backup application names.
For Raft, require a configured voter, its current installation generation and a matching durable log acknowledgement.
Never derive votes from `pg_stat_replication`, a slot, an application name or an image-transfer connection.

**Sources:** Local PostgreSQL 18.0 experiment above; `pg_basebackup.c`, `receivelog.c` and `syncrep.c`.

## 4. When another transfer is better

| Starting condition | Candidate | What it avoids and what remains |
| --- | --- | --- |
| C has compatible state and continuous WAL | [Replay only](../recovery/follower-bootstrap.md#2-find-the-first-missing-byte) | Avoid all image traffic. Compare replay time with building a newer image. Use [the rejoin policy](../decisions/former-primary-rejoin.md) for a divergent former primary. |
| A recent verified image is accessible near C | Restore the image, then retrieve archive and live WAL | Avoid a new checkpoint and live scan. Reject a gap between the image and retained log. For repeated joins, reuse one immutable image rather than repeat a live scan. |
| C has a verified backup chain and the donor has WAL summaries | [Native incremental backup and `pg_combinebackup`](../recovery/follower-bootstrap.md#can-postgresql-copy-only-the-blocks-that-c-lacks) | Reduce network bytes when few blocks changed. Pay for reconstruction and verification. An arbitrary old data directory is not a reference backup. |
| Storage can capture all volumes together | [Frozen snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L412-L429) of a qualified standby, then clone or export | Avoid a new online backup session. Include [WAL and all tablespaces at the same instant](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L431-L450). Expect crash recovery. Check copied slots, identity and uncommitted WAL. Cross-zone export may still copy all blocks. |
| A spare donor can stop | [Two-pass `rsync`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L452-L463) | Copy live, stop the donor, then repeat with `--checksum`. The final comparison needs downtime. Stopping B while C is unavailable removes A's only quorum partner. |
| No reusable image, no storage integration | [Online streamed copy](#2-the-two-streams) | Portable across the three zones. Prefer a qualified standby if it has enough I/O capacity. Otherwise compare a primary copy against the cost of delaying repair. |

**Different architectures.** [Neon requests a compute image at a specified nonzero LSN when available](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1336-L1362).
That depends on [page-server history](../research/existing-solutions/neon.md#5-recovery-and-bootstrap). A PostgreSQL live backup cannot select an arbitrary historical file image this way.
[PolarDB uses a physical copy](../recovery/follower-bootstrap.md#polardb-separate-physical-provisioning-from-learner-progress) and [can add a learner first](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L885).
That separation is useful even if the transfer stays identical to [BiHA's default tool](#1-what-biha-actually-runs).

**Sources:** PostgreSQL `backup.sgml`, [follower bootstrap](../recovery/follower-bootstrap.md), Neon `compute.rs`, PolarDB `paxos.cc` and the BiHA manuals above.

## 5. Installation and selection

**Proposal, not a final protocol.** Compare a repository restore against a fresh standby copy first. Use a primary copy as the portable fallback.
For the live-copy trial, use plain format, `-X stream`, a dedicated named slot, `--checkpoint=spread` and `--no-estimate-size`.
Keep synchronization, checksums and the manifest. Compare `fast` separately. Provision the slot before use or request creation explicitly.

1. Reserve retention on the actual upstream. If B supplies the image but A supplies later WAL, prove continuity on A independently.
   Set a disk budget and release abandoned slots. A slot on B does not reserve anything on A.
2. Stage the image, WAL and mapped tablespaces outside the active installation. Verify the manifest and required WAL before local configuration changes.
   Keep C's durable term, vote and identity separate. Do not start a copy with the donor's authority.
3. Establish [redo start R, endpoint E and committed boundary K](../recovery/follower-bootstrap.md#4-what-the-backup-actually-covers).
   Verify the base belongs to the selected history. Enforce [the replay limit before redo](../reviews/commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo), including extra WAL collected during transfer.
4. Recover in isolation. Record the verified image generation, membership at K, included entry and retained suffix before advertising installation.
   After interruption, require a complete matching generation or repeat installation. A manifest rename alone cannot switch multiple volumes atomically.
5. Catch up as a learner. Test read readiness independently of membership. Admit C through the agreed configuration protocol.
   Release transfer retention only after the permanent WAL path covers the handoff.

**Selection model.** Let `T` be elapsed time through image verification and `L` the remaining WAL bytes at that instant.
For sustained replay rate `r` and incoming rate `w` in the same units, estimate `T + L / (r - w)` when `r > w`.
Do not charge parallel WAL transfer twice. Include reconstruction, download and startup delays where applicable.
If `r <= w`, this model predicts no catch-up under steady load. A smaller image alone cannot fix that.

**Next comparison:** Use the same workload and data size for repository restore, standby copy, primary spread and primary fast.
Measure time to recover, time to voter admission, cross-zone bytes, retained WAL peak, full-page images and p99 commit latency on A.
Interrupt each at mid-copy, after manifest rename and during handoff. Repeat with failed archiving, B promoted and the original source unavailable.
No measured result yet establishes which method is fastest.

**Sources:** [bootstrap admission rules](../recovery/follower-bootstrap.md#6-proposed-transfer-and-admission-rules), [commit review](../reviews/commit-replication-review.md), [the bootstrap proposal](../decisions/follower-bootstrap.md) and sections 2–4 above.
