# How to bootstrap a PostgreSQL follower

## 1. Answer to Q15

**A follower needs a recoverable database image and a continuous WAL path from that image. It does not always need a new copy from the leader.**
Assume three zones. A leads, B is current and C needs to join or catch up.
First check C's history and the availability of the missing bytes. Lag in hours or gigabytes is a cost signal, not a correctness test.

**Transfer mechanism:** Keep `pg_basebackup -X stream` as the portable live-copy baseline.
The [state transfer study](../experiments/state-transfer.md) compares alternatives and separates client options from server costs.
In a [local PostgreSQL 18.0 test](../experiments/state-transfer.md#3-a-backup-connection-can-release-a-waiting-commit), one primary had `synchronous_standby_names='*'` and no standby.
An insert with `synchronous_commit=on` waited in `SyncRep`. Starting `pg_basebackup -X stream` with its temporary slot released the writer during file transfer.
The backup stream reported flush, not replay. This test did not simulate Raft or data loss.
Exclude backup connections from synchronous selection and from Raft votes.
Two later PostgreSQL 18.0 tests used one host. The [donor comparison](../experiments/reusable-snapshots.md#4-local-donor-comparison) ran four `pgbench` clients with only B synchronous.
It compared no backup, one backup from A and one from B, three runs each.
The [reuse test](../experiments/reusable-snapshots.md#reuse-experiment-with-replay-paused) restored two private copies per donor, first without streaming, then with streaming from A.
The [multi-recipient cost comparison](../experiments/reusable-snapshots.md#6-when-does-reuse-pay) is a calculation, not a timed distribution test.

```mermaid
flowchart TD
    C{"What does C have?"} -->|Divergent or uncertain| D["Fence and assess under the rejoin policy"]
    C -->|Compatible state| W{"Continuous selected WAL from C's redo point?"}
    W -->|Yes| R["Replay and catch up"]
    W -->|No| I{"Usable backup beyond the gap?"}
    C -->|Empty| I
    D -->|Repair succeeds| R
    D -->|Rebuild| I
    I -->|Yes| F["Restore full or combined backup"]
    I -->|No| B["Obtain a fresh base from a qualified standby or primary"]
    F --> V["Verify staged files, history and required WAL"]
    B --> V
    V -->|Valid| R
    V -->|Invalid| X["Stay isolated and reselect source"]
    R --> A["Verify installed state and membership before admission"]
```

The [WAL path](#2-find-the-first-missing-byte) is preferable when replay can catch up cheaply.
The [physical alternatives](#3-how-to-bridge-a-gap) include a standby backup, an existing backup chain and storage snapshots.
An online backup has [several recovery positions](#4-what-the-backup-actually-covers), not one Raft index.
The [comparison](#5-what-other-systems-transfer) motivates a [proposed transfer protocol](#6-proposed-transfer-and-admission-rules) and [failure and cost tests](#7-failure-tests-and-costs).

**Evidence:** PostgreSQL 18.0 source and manual at `3d6a828938a5fa0444275d3d2f67b64ec3199eb7`. Other systems are identified below.
The diagram is a decision aid. This study used source analysis. The linked local tests came later and did not exercise the entire diagram.
The [research requirements](../architecture/replication-reliability.md#7-agreed-research-scope) remain inputs. Neither log representation is assumed.

## 2. Find the first missing byte

For a compatible standby, inspect the **earliest WAL required on restart**. The latest received byte alone does not establish that the files can recover.
PostgreSQL [tries the archive, local `pg_wal`, then configured streaming and retries](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L627-L651).
If A recycled a segment, [an archive can still supply it](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L786-L796).
B can [relay WAL it received or restored from archive](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1011-L1037).
Configure C's upstream explicitly. Native cascading is asynchronous; B's acknowledgement does not certify C's copy.

**Example, in illustrative segment numbers on one branch.** C needs segments 40–90. A retains 70–90. B retains 55–90.
If the archive has 40–54, C can restore those and stream the rest from B. If 53 is absent everywhere, streaming from 54 cannot repair the gap.
A backup whose redo requirement starts at 60 can bridge it if all required later WAL is available.
A backup completed at 60 but requiring replay from 50 still needs 53, unless the backup already contains it.

**Prevent a second gap.** With `pg_basebackup -X stream`, [reuse a named physical slot for the standby on that upstream](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L607-L625).
The automatic temporary slot does not protect the handoff after the backup connection closes.
Before switching C from B to A, verify overlapping WAL coverage on A. A slot on B does not reserve anything on A.
[Slot retention can be unlimited or capped at checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4595-L4606).
PostgreSQL 18 also supports [idle slot invalidation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4620-L4633).
Monitor retained bytes, free space and slot validity. A newly created slot cannot recover deleted files.

**Different problem:** A divergent former primary follows [the rejoin policy](../decisions/former-primary-rejoin.md).
[`pg_rewind` skips equal timeline IDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L373-L378).
It is not a way to fill missing WAL on an ordinary lagging standby.

**Sources:** `high-availability.sgml`, `pg_basebackup.sgml`, `config.sgml`, `pg_rewind.c` and the rejoin policy, linked above.

## 3. How to bridge a gap

| Candidate | What crosses the network | Conditions and costs |
| --- | --- | --- |
| Existing verified base backup | Backup from its repository, then missing WAL | Can avoid a live database scan. Check the [redo interval](#4-what-the-backup-actually-covers), timeline and subsequent WAL before restoring. |
| Fresh `pg_basebackup` from B | Full physical copy and WAL from B | [B must accept replication connections; A must generate full-page writes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_basebackup.sgml#L81-L112). This moves read load to B. If B is A's only healthy peer, monitor quorum latency. |
| Fresh `pg_basebackup` from A | Full physical copy and WAL from A | Simple fallback with [streamed WAL retention](#2-find-the-first-missing-byte). Qualify the donor and the completed backup before admitting C. |
| Incremental backup chain | Changed blocks, whole files and WAL; also any dependencies C lacks | Useful if a verified earlier backup is already near C. [Combine the chain into a full output directory](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_combinebackup.sgml#L33-L57) before recovery. |
| Storage snapshot or clone | Depends on storage placement and changed blocks | [Capture data, WAL and tablespaces consistently across volumes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L413-L445). A crash-consistent image can contain a rejected suffix. Require independent history validation. |

### Can PostgreSQL copy only the blocks that C lacks?

**Not from an arbitrary stale `PGDATA` with the native incremental backup interface.**
`pg_basebackup --incremental` takes [a prior backup manifest, not C's last replay LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L869-L878).
The donor needs [WAL summaries covering the start of the reference backup through the start of the new backup](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L880-L894).
The server [checks coverage per timeline and fails on holes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup_incremental.c#L510-L537).
`summarize_wal` [defaults to off on primaries and standbys](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4402-L4415).
Set [summary retention](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4426-L4443) for the intended backup interval.
On a standby, [a new restartpoint is necessary](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L936-L944).

The [per-file decision](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup_incremental.c#L806-L819) can favor copying the entire file:

```c
	if (nblocks * BLCKSZ > size * 0.9)
		return BACK_UP_FILE_FULLY;
```

`pg_combinebackup` [checks the initial full backup and each predecessor's timeline and start LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_combinebackup/pg_combinebackup.c#L551-L577).
[`--clone` can reduce local copying on suitable filesystems](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_combinebackup.sgml#L170-L182), but checksum work can still require reads.
Summaries identify changed blocks. They do not replace [the actual WAL required for recovery of the resulting image](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L897-L915).

**Inference:** A missing old WAL segment need not prevent a *new* incremental backup if its summary and the backup chain survive.
The missing segment must fall outside the resulting image's required replay range. If no reusable base exists, obtain a complete image.
This does not require transferring the complete image from A.

**Sources:** `pg_basebackup.sgml`, `backup.sgml`, `config.sgml`, `basebackup_incremental.c`, `pg_combinebackup.c` and `pg_combinebackup.sgml`.

## 4. What the backup actually covers

An online physical backup copies files over time. Do not equate the backup start, the checkpoint record, the endpoint and Raft's last included entry.

| Boundary | PostgreSQL evidence | Use in the proposal |
| --- | --- | --- |
| R: first required redo position | PostgreSQL [takes the checkpoint record location and its redo pointer separately](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8952-L8966). | Retain WAL from R, not just from the end of the file copy. |
| E: backup endpoint | A primary [inserts `XLOG_BACKUP_END`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9293-L9304). A standby [reports its minimum recovery point](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9288-L9292), which [can exceed the exact requirement](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9254-L9257). | Use E as a conservative recovery requirement. It does not certify quorum commitment. |
| K: chosen snapshot boundary | [Recovery needs the backup-end condition and sufficient replay, then checks the files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L2232-L2256). | Select a complete committed entry covering E on the same history. Verify actual recovery through K before installing it as a snapshot. |

The [consistency check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L2238-L2239) is a PostgreSQL check, not a Raft check:

```c
	if (!reachedConsistency && !backupEndRequired &&
		minRecoveryPoint <= lastReplayedEndRecPtr)
```

**Critical distinction:** A primary can [persist pages ahead of the committed prefix](../research/postgresql-internals/speculative-pages.md).
Never label a copy with the commit position observed at backup start. Require evidence that the copied state belongs to the selected branch through K.
If the donor loses authority and the backup end is on a rejected branch, discard the candidate. A replay limit cannot undo rejected pages.
For a first design, prefer a donor restricted to committed replay. Accept a primary backup only with a verified history covering its contents and endpoint.

Verify the manifest and required WAL with `pg_verifybackup` on a plain backup.
[WAL parsing is limited to plain format](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_verifybackup.sgml#L36-L53).
The tool [does not check extra WAL outside the required range](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_verifybackup.sgml#L98-L118).
Validate the rest of the selected prefix separately. A successful verification does not replace recovery or establish authority.

**Sources:** `xlog.c`, `xlogrecovery.c`, `pg_verifybackup.sgml` and the [persistence study](../research/postgresql-internals/speculative-pages.md).

## 5. What other systems transfer

### BiHA: provision a follower from the leader

**Vendor documentation, Postgres Pro Enterprise 18.** In the [new follower procedure](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-ADDING-FOLLOWER),
`bihactl node add` targets an empty directory and copies the leader using `pg_basebackup` or `pg_probackup`.
The [documented default](../experiments/state-transfer.md#1-what-biha-actually-runs) requests a fast checkpoint, a named slot and parallel WAL streaming.
The [restore procedure](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RECOVERY) also accepts a restored, synchronized streaming standby through `--convert-standby`.
[Cascading replication](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURING-CASCADING-REPLICATION) can prefer a follower and seek another source when WAL stops arriving.
That is a streaming retry, not evidence that an interrupted image copy resumes.
The [BiHA study](../research/existing-solutions/biha.md#6-repair-and-restore) documents slot retention and repair, but not a Raft snapshot index or atomic voting-state installation.

### Neon: replace compute and WAL storage separately

**Verified source.** Compute [selects a startup position according to its role](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1610-L1650).
The page server [waits for an explicit LSN and checks its garbage collection cutoff](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2698-L2713).
The ordinary [startup archive contains non-relation state, generated control data and synthetic WAL](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/basebackup.rs#L1-L11).
It [omits ordinary relation contents except initialization forks](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/basebackup.rs#L434-L447).
Compute [retries backup requests](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1382-L1410).
That small transfer depends on remote page access. It cannot initialize an ordinary PostgreSQL data directory by itself.

Replacing a safekeeper is a different operation. A peer supplies [control state and retained WAL](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L340-L376).
It [holds WAL removal during transfer](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L401).
A [missing required segment](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L191-L215) or [term change](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L414-L431) can abort the resident transfer.
The recipient [stages and syncs files before validation](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L761).
Reuse the retention and staging rules, not the assumption that compute can fetch missing pages later.

### PolarDB: separate physical provisioning from learner progress

**Verified source, X-Paxos path.** For a third data-bearing follower, `pgxc_ctl` can [run `pg_basebackup` from the primary locally](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L1174-L1187).
The remote path [creates a tar backup with streamed WAL](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L718-L723) and [copies the archives](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L732-L741).
The [backup includes DMA consensus state](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/basebackup.c#L337-L358).
The controller [requests membership separately](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/pgxc_ctl/datanode_cmd.c#L1481-L1527).
The leader [uses learner match-index distance to trigger a membership change](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2158-L2166).

[Consensus purge progress limits WAL removal](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L10071-L10097).
The [missing predecessor path](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2575-L2584) does not install a database image.
The reviewed paths do not establish automatic rebuild after a gap or an atomic binding between the copied files and one committed index.

### etcd Raft: reconnect a snapshot to a retained log

**Verified library behavior.** When [append cannot read the preceding term or entries](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L624-L648), the leader can [defer or send a snapshot](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L666-L690).
The [snapshot carries index, term, configuration and application data](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/storage.go#L239-L262).
[Configuration includes both sets in a joint change](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raftpb/raft.proto#L127-L142).
The recipient's [current term, vote and commit state](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raftpb/raft.proto#L101-L105) are distinct from the included entry's term.

The [progress tracker explicitly allows another donor and a different snapshot index](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/tracker/progress.go#L68-L77).
In the [snapshot response path](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1519-L1537), the decisive branch is:

```go
				case pr.State == tracker.StateSnapshot && pr.Match+1 >= r.raftLog.firstIndex():
```

This is **entry arithmetic**, not LSN arithmetic. A matching local entry can [advance commitment without restoring the image](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1903-L1911).
That shortcut assumes valid local state. Do not apply it to a damaged `PGDATA`.
The [application may call `Advance` before snapshot application finishes](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/node.go#L158-L178).
Neither transport success nor a library progress update proves PostgreSQL can serve queries.

**Sources:** Enterprise 18 administration and setup manuals; Neon `compute.rs`, `page_service.rs`, `basebackup.rs`, `pull_timeline.rs`; PolarDB `datanode_cmd.c`, `basebackup.c`, `xlog.c`, `paxos.cc`; etcd Raft `raft.go`, `storage.go`, `raft.proto`, `progress.go`, `node.go`. Each range is linked above.

## 6. Proposed transfer and admission rules

**Recommendation for evaluation:** Separate authority from data transfer. A identifies the selected history. A, B or a trusted repository can provide bytes.
Do not require a separate snapshot service or assume one PostgreSQL backup equals one Raft snapshot.

```mermaid
sequenceDiagram
    participant A as Leader A
    participant B as Donor B
    participant C as Isolated recipient C
    A->>C: Identify group, target history and membership
    C->>B: Request compatible base and protect required WAL
    B-->>C: Stage files, manifest, history and WAL from R
    A-->>C: Confirm committed boundary K covering E and suffix availability
    C->>C: Verify copy and recover through K in isolation
    C->>C: Persist install record and recipient identity
    C-->>A: Report verified boundary and term
    A->>C: Replicate remaining entries and membership changes
    C-->>A: Report durable and replay positions separately
    A->>C: Admit only under the effective configuration
```

1. **Identify the recipient.** A new node needs a distinct identity and a committed membership path as a learner.
   A returning voter retains its own durable term and vote. Do not erase it from quorum calculations during repair.
   If that state is lost, fence the old identity and use an explicit replacement procedure, not a copied donor vote.
2. **Protect the interval.** Reserve the required segments and timeline histories before copying. Keep a continuous source for the suffix after K through handoff.
   If the physical donor and log sender differ, verify both ranges. If consensus uses a second log, retain its matching entries too.
3. **Describe the image.** Bind the transfer ID to the system identifier, group, timeline ancestry, R, E, K, the term of K, the membership effective at K and the manifest digest.
   Include both voter sets during a joint change. For sequential indexes include the index-to-LSN mapping. For native WAL verify the next complete record, not `K + 1` bytes.
4. **Stage and activate.** Keep partial files and tablespaces separate from the active directory. Sync staged contents and a durable installation record.
   Recover with client access, voting and promotion disabled. Persist which generation is complete before switching to it.
   After a crash, use only a verified generation or restart installation. Never mix old tablespaces with new control files.
5. **Catch up.** Recheck leadership, history and membership. Recover through K, then apply subsequent decisions in order.
   Do not let an old snapshot roll back a newer durable term, vote or committed prefix. Release retention only after the next source can continue.

| Capability | Proposed earliest permission |
| --- | --- |
| Report transfer progress | While staging. These reports do not count toward commitment. |
| Acknowledge replicated WAL | After verified durable installation and matching durable log continuity. A learner's acknowledgement never counts toward quorum. |
| Serve explicitly stale reads | After PostgreSQL consistency, verified committed replay through K and explicit read admission. Fresh primary reads still require [authority and snapshot checks](../architecture/extension-feasibility.md#4-transaction-and-read-boundaries). |
| Vote | Only with intact local voting state, valid log freshness checks and voter status under the effective configuration. Require completed repair for a returning voter. |
| Lead and accept writes | Only after eligibility, election, guarded promotion and current-term commitment. Copy completion confers no authority. |

**Compatibility boundary.** Preserve ordinary PostgreSQL backup and recovery when consensus is disabled.
Keep a PITR restore isolated from live membership. A restored copy must be able to decode historical WAL without activating a duplicate voter.
Stock tools supply files and PostgreSQL metadata. The proposed installation record, consensus history checks, guarded replay and re-admission need integration work.
The [extension feasibility study](../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin) leaves the precise core interfaces open.

**Sources:** Design proposals derived from [backup boundaries](#4-what-the-backup-actually-covers), [implementation evidence](#5-what-other-systems-transfer), [the rejoin policy](../decisions/former-primary-rejoin.md) and [Raft metadata constraints](../architecture/replication-reliability.md#8-can-wal-serve-as-the-raft-log).

## 7. Failure tests and costs

These are model and benchmark inputs, not reported results.

| Event to inject | Required outcome |
| --- | --- |
| Donor B fails or becomes primary halfway through the copy | [PostgreSQL rejects a standby backup interrupted by promotion](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L1271-L1286). Reject incomplete generations and restart from a qualified donor. Do not splice two copies. |
| A fails while C installs a snapshot | Revalidate with the new authority. If only B remains eligible in a three-voter set, do not manufacture a quorum from partial C. |
| Archive unavailable, slot invalidated or required entry compacted | Verify another continuous path. Otherwise choose a newer base or stay isolated. Never skip a gap. |
| C crashes before or after activating staged files | Recover one complete generation with C's own durable voting state. No early success, vote or read. |
| Membership changes during transfer | Restore the configuration at K and process later entries. A removed recipient cannot readmit itself. |
| Donor contains rejected pages, or two branches reuse a timeline ID | Refuse ambiguous ancestry even if manifest checksums match. A known committed prefix must never regress. |
| Restore an old PITR backup beside the live cluster | No contact as the donor, no inherited vote and no client traffic before deliberate admission. |

**TLA+ model.** Model three nodes, two competing histories, a retained-log floor, an image boundary and an interrupted installation.
Track durable generation separately from copy progress, commit and replay. Check that no counted acknowledgement depends on a partial image.
Check that every installed prefix belongs to the selected history, acknowledged transactions survive, and a node cannot vote twice in a term.
Liveness requires a stable majority, an available source and enough sustained transfer and replay capacity.

**Benchmark plan.** Compare archive plus streaming, standby and primary base backups, repository restore, and a locally cached incremental chain.
Measure network bytes per link, donor reads, recipient writes, peak staging space, retained WAL, primary commit latency and time to restore redundancy.
Track first successful write after failover separately. Repeat with a slow archive and a saturated standby donor.

For a fixed starting backlog `D`, sustained replay rate `r` and incoming WAL rate `w`, estimated catch-up time is `D / (r - w)` when `r > w`.
At 120 GiB behind, 300 MiB/s replay and 200 MiB/s generation, this is about 20.5 minutes.
If `r <= w`, backlog cannot shrink under those assumptions. For a rebuild include WAL generated during copying and verification before estimating the remaining replay.

**Open decisions:** How can either log representation certify K and the effective membership for a live backup?
How can activation across tablespaces survive a crash? How much WAL can the healthy majority retain without endangering writes?
[The bootstrap proposal](../decisions/follower-bootstrap.md) records the recommendation for review, not an accepted architecture.

**Sources:** `basebackup.c`, [Q12–Q15](../open-questions.md) and the [proposed admission rules](#6-proposed-transfer-and-admission-rules).
