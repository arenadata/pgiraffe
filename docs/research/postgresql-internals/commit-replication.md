# Commit replication: WAL positions, MVCC and Raft

## 1. Can PostgreSQL assign an LSN before replication?

**Yes. An LSN tells PostgreSQL where the WAL bytes are. It does not tell a reader which rows are visible.**
The proposed protocol uses the end of a transaction's commit record as the position that consensus must cover.
The leader can assign that position before it sends the record to followers.

```mermaid
flowchart LR
    H["Change a heap page"] --> W["Insert WAL and assign LSNs"]
    W --> F["Flush local WAL"]
    F --> S["Send WAL to followers"]
    S --> Q["Raft commits a prefix"]
    Q --> G{"Does it include the SQL commit record?"}
    G -->|No| N["Keep the transaction private"]
    G -->|Yes| P["Allow publication under valid leadership"]
    P --> V["Fresh snapshots can see the row"]
    P --> R["Client can receive success"]
```

The diagram shows a **proposal** for ordinary logged writes on a primary. It uses PostgreSQL's existing physical sender order.
The [LSN calculation](#2-an-lsn-is-a-byte-position) locates records. The [two-transaction example](#3-one-wal-prefix-two-transaction-outcomes) shows why a replicated insert can stay invisible.
The [PostgreSQL 18.0 commit path](#4-what-postgresql-does-at-commit) already separates local commit from visibility.
The [Raft proposal](#5-replicating-a-commit-with-raft) adds a mandatory decision before publication.
[Restart and rejoin](#6-when-the-leader-loses-its-history) require a separate rule for files that already contain rejected changes.
The [timeline history](#7-how-timelines-identify-a-fork) locates the fork. The [rejoin policy](#8-choosing-a-rejoin-method) compares catch-up, rewind and rebuild.

## 2. An LSN is a byte position

PostgreSQL defines an LSN as a [64-bit WAL position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogdefs.h#L17-L29).
It prints the [high and low 32 bits in hexadecimal](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogdefs.h#L38-L43), separated by `/`.
For example, `0/1600068` is 104 bytes after `0/1600000`. The slash does not separate a segment number from a record number.
PostgreSQL uses the [configured segment size to find the segment and offset](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlog_internal.h#L106-L120).

Consider three illustrative records on one WAL page. Assume 8-byte alignment and no intervening page header.
These sizes illustrate the arithmetic, not a measured SQL trace.

| Entry | WAL record | Raw bytes | Reserved bytes | Start LSN | End LSN |
| --- | --- | ---: | ---: | --- | --- |
| 1 | T1 inserts A | 100 | 104 | `0/1600000` | `0/1600068` |
| 2 | T2 inserts B | 77 | 80 | `0/1600068` | `0/16000B8` |
| 3 | T2 commits | 40 | 40 | `0/16000B8` | `0/16000E0` |

[`ReserveXLogInsertLocation` aligns the length and reserves usable WAL bytes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L1120-L1143).
It excludes WAL page headers from that count. It then [converts the positions to physical LSNs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L1145-L1147):

```c
	*StartPos = XLogBytePosToRecPtr(startbytepos);
	*EndPos = XLogBytePosToEndRecPtr(endbytepos);
	*PrevPtr = XLogBytePosToRecPtr(prevbytepos);
```

Entry 3's [`xl_prev` field](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogrecord.h#L41-L55) points to **the start of entry 2**, `0/1600068`.
Subtracting one from entry 3's start gives a byte in entry 2's padding. It does not find the previous record.
Across a page boundary, even the previous end and the next start can differ.

**Protocol consequence:** Raft needs an ordered log, not PostgreSQL byte addresses specifically.
The [candidate mapping](#5-replicating-a-commit-with-raft) uses a complete record's end LSN. A sequential Raft index would still need a mapping to the corresponding WAL boundary.

**Sources:** `xlogdefs.h`, `xlog_internal.h`, `xlogrecord.h` and `xlog.c`, linked above.

## 3. One WAL prefix, two transaction outcomes

Continue the [example](#2-an-lsn-is-a-byte-position). T1 stays open. T2 inserts a different row and commits.
Assume the leader publishes T2 after Raft commits the entire prefix through `0/16000E0`.

```mermaid
sequenceDiagram
    participant T1 as Session 1
    participant W as Leader WAL
    participant T2 as Session 2
    participant T3 as Reader
    T1->>W: INSERT A, end 0/1600068
    T2->>W: INSERT B, end 0/16000B8
    T2->>W: COMMIT, end 0/16000E0
    Note over W,T2: Raft commits all three records. T2 finishes.
    Note over T1: T1 is still open
    T3->>T3: Take a fresh snapshot
    Note over T3: B is visible. A is not.
```

The two inserts use different transaction IDs (XIDs). The heap code [sets the inserting XID in the tuple's `xmin`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2278-L2291).
The reader's snapshot [records active XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2304-L2324).
PostgreSQL checks [the snapshot bounds](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1870-L1885) and [the active list](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1925-L1927).

For an ordinary insert by another transaction, [`HeapTupleSatisfiesMVCC` checks the snapshot before consulting commit status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1063-L1067):

```c
		else if (XidInMVCCSnapshot(HeapTupleHeaderGetRawXmin(tuple), snapshot))
			return false;
		else if (TransactionIdDidCommit(HeapTupleHeaderGetRawXmin(tuple)))
			SetHintBits(tuple, buffer, HEAP_XMIN_COMMITTED,
						HeapTupleHeaderGetRawXmin(tuple));
```

Even a [committed hint on the tuple does not override the snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1076-L1087).
If T1 aborts, its insert can stay in the committed physical log. There is no need to remove T2's records.
If T1 commits later, that decision gets its own [commit record](#4-what-postgresql-does-at-commit).

**Sources:** `heapam.c`, `procarray.c`, `snapmgr.c` and `heapam_visibility.c`, linked above.

## 4. What PostgreSQL does at commit

This trace covers a normal transaction that writes logged data with `synchronous_commit=on` and a configured synchronous standby.
The [heap modification and WAL insertion](wal-emission.md#1-one-logged-heap-insert) can happen long before the SQL `COMMIT`.

```mermaid
flowchart TD
    C["Insert SQL COMMIT record at end LSN C"] --> F["Flush WAL through C locally"]
    F --> X["Mark XID committed in pg_xact"]
    F --> S["Physical sender can transmit through C"]
    X --> W["Wait for synchronous replication"]
    S --> A["Standby confirms flush through C"]
    A --> W
    W -->|Confirmed| E["End transaction in ProcArray"]
    W -.->|User cancels wait| E
    E --> V["New snapshots can see the row"]
```

The backend [logs the SQL commit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1442-L1455), then [flushes through `XactLastRecEnd` and records local commit status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1498-L1508).
Separately, the primary's physical sender [uses locally flushed WAL as its upper bound](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3190-L3199).
The sender does not need to wait for the backend to enter its replication wait.

The [comment at the wait site](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1553-L1557) explains why other readers still exclude this XID:

```c
	 * Note that at this stage we have marked clog, but still show as running
	 * in the procarray and continue to hold locks.
	 */
	if (wrote_xlog && markXidCommitted)
		SyncRepWaitForLSN(XactLastRecEnd, true);
```

After the wait, [`ProcArrayEndTransaction` ends the transaction's active status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2384-L2389).
The dashed path matters: [a user can cancel the wait after local commit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325).
The server issues a warning. Cancellation does not roll back T2. This path cannot enforce a mandatory [Raft publication rule](#5-replicating-a-commit-with-raft).

**Sources:** `xact.c`, `walsender.c` and `syncrep.c`, linked above.

## 5. Replicating a commit with Raft

**Proposal, not PostgreSQL 18.0 behavior.** Reuse WAL generation and physical transport. Separate these positions on the leader:

| Position | Meaning | What it does not prove |
| --- | --- | --- |
| Local insertion position | [Tip of reserved WAL space](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L9481-L9495). PostgreSQL [reserves space](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L859-L870) before [copying the record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L908-L930). | All reserved bytes are ready to send. |
| Local flush position | [WAL durable on this primary](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3190-L3199). | A follower has the same bytes. |
| `raft_commit_lsn` | Proposed end of the last complete record in the prefix committed under Raft rules. | Every transaction in that prefix has committed, or every follower has replayed it. |

Take three full voters in a fixed configuration. A is the leader. All three example records belong to A's current term.

```mermaid
sequenceDiagram
    participant A as Leader A
    participant B as Follower B
    participant C as Follower C
    A->>A: Flush locally through 0/16000E0
    A->>B: Append matching WAL through 0/16000E0
    A->>C: Append matching WAL through 0/16000E0
    Note over C: Reply delayed
    B->>B: Verify prefix and flush WAL
    B-->>A: Durable through 0/16000E0
    A->>A: A and B form a majority. Advance raft_commit_lsn.
    A->>A: Publish T2. T1 stays open.
```

The leader already knows T2's end LSN before sending the batch. It does not allocate another LSN when B replies.
If B had confirmed only `0/16000B8`, both inserts could be durable on a majority while T2's decision remained unconfirmed.
The leader must keep T2 private and withhold success in that case.

For a transaction on the selected history under valid leadership, the necessary position check is `raft_commit_lsn >= transaction_commit_end_lsn`.
This is a **publication condition**, not a replacement for the [snapshot test](#3-one-wal-prefix-two-transaction-outcomes).
It assumes Raft has already established commitment under the applicable term and membership rules.
The [matching-key question](../../architecture/extension-feasibility.md#2-extension-components) remains open: equal byte positions alone cannot prove identical histories.
The [challenge review](../../reviews/commit-replication-review.md) explains when a follower can publish first and what fresh reads and failover still require.

**Open implementation choice:** Where can PostgreSQL enforce this condition through cancellation, backend exit and restart?
Waiting inside [heap WAL insertion](wal-emission.md#1-one-logged-heap-insert) would hold a page lock during network I/O.
Waiting only before the client reply would not protect other readers.
The [transaction and read boundaries](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries) also cover prepared decisions and stale leaders.

**Sources:** `xlog.c`, `walsender.c`, [Consensus alternatives](../existing-solutions/consensus-comparison.md) and [extension feasibility](../../architecture/extension-feasibility.md).

## 6. When the leader loses its history

See [speculative pages and promotion](speculative-pages.md) for the PostgreSQL 18.0 write paths and the final replay before a standby becomes primary.

Suppose A loses contact before either follower stores T2's commit record. B and C elect B and choose a different suffix.
Even if no client saw T2, A may already have [written dirty pages after a local WAL flush](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4330-L4348).
Its [transaction status can also reach disk at checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/clog.c#L933-L946).
Deleting WAL does not undo those writes. [Redo can skip a page whose LSN is already high enough](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogutils.c#L408-L424).

### Can a heartbeat undo the old leader's WAL?

No. In etcd Raft, a [heartbeat updates commit progress and gets a reply](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1827-L1830).
The [append path checks the preceding entry, finds the first conflict and replaces the uncommitted suffix](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/log.go#L107-L141).
A conflict with a Raft-committed entry is an invariant violation. A local flush alone does not establish Raft commitment.

```mermaid
flowchart TD
    A["Fence returning node A. Preserve its WAL."] --> B{"Is the data directory compatible with the selected history?"}
    B -->|Yes| C["Follow the new timeline and replay missing WAL"]
    B -->|No or unknown| D{"Can pg_rewind identify the fork and read the required WAL?"}
    D -->|Yes, prerequisites met| E["Repair A from B, then replay B's WAL"]
    D -->|No| F["Rebuild A from a trusted base backup"]
    E -->|Repair fails| F
```

**Stock PostgreSQL 18.0:** A standby can have received more WAL than it has replayed.
When checking a descendant timeline, [recovery refuses a fork before its replay position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L4172-L4188).
An unreplayed tail alone does not imply a damaged data directory. On a former primary, however, [normal execution changes pages before WAL insertion](wal-emission.md#1-one-logged-heap-insert).
The absence of standby replay on A proves nothing about those pages.

### What `pg_rewind` repairs

Use the new primary B as the source and the stopped former primary A as the target.
Stock `pg_rewind` [uses timeline histories to locate the fork](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L379-L398).
It [scans A's WAL from the last common checkpoint to identify changed blocks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L481-L495).
It [copies those blocks and other files, including `pg_xact`, from B](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_rewind.sgml#L384-L400).
Then [A replays B's WAL to reach consistency](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_rewind.sgml#L82-L93). It does not execute inverse WAL operations.

**Preserve A's old WAL before replacing anything.** If the segments are missing, [`-c` can retrieve them from an archive](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_rewind.sgml#L373-L381).
The target needs [data checksums or `wal_log_hints`, plus `full_page_writes`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_rewind.sgml#L96-L111).
If repair cannot complete, rebuild from a trusted backup. Repair discards A-only transactions. It cannot restore a lost client guarantee.

**Design constraint:** Stock `pg_rewind` [skips rewind for equal timeline IDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L373-L378):

```c
	if (target_tli == source_tli)
	{
		pg_log_info("source and target cluster are on the same timeline");
		rewind_needed = false;
		target_wal_endrec = 0;
	}
```

A Raft term change alone cannot identify a PostgreSQL fork. Preserve a distinct timeline and accurate fork point for divergent writable histories.
If the protocol permits same-timeline divergence, defer automatic rewind until the tool can identify that fork. Rebuild in the meantime.

**Q11 decision:** [The rejoin policy](../../decisions/former-primary-rejoin.md) selects offline `pg_rewind` for a divergent former primary, with rebuild as the fallback.
The [failure trace](wal-emission.md#4-a-three-node-failure) distinguishes rejecting a physical suffix from aborting T1 on an accepted prefix.
Keep both histories available for future `pg_rewind` support.

Three precedents address different parts of the problem:

- [BiHA](../existing-solutions/biha.md#6-repair-and-restore): the vendor documents heartbeat-only trimming and rewind. Election votes do not confirm a particular SQL commit.
- [Neon](../existing-solutions/neon.md#3-election-and-fencing): the proposer uses term history to select WAL. Its [compute bootstrap](../existing-solutions/neon.md#5-recovery-and-bootstrap) differs from reusing a local data directory.
- [PolarDB](../existing-solutions/polardb.md#3-sql-visibility-and-page-writes): page-write checks address persistent divergence. They complement the [replay boundary](../existing-solutions/polardb.md#6-replay-and-rejoin).

**Sources:** `bufmgr.c`, `clog.c`, `xlogutils.c`, `xlogrecovery.c`, `pg_rewind.c`, `pg_rewind.sgml`, etcd `raft.go` and `log.go`, and the three linked studies. The examples are source-based illustrations, not cluster test results.

## 7. How timelines identify a fork

A **timeline** is a branch of PostgreSQL WAL history. Its timeline ID (TLI) identifies the branch. An [LSN](#2-an-lsn-is-a-byte-position) locates bytes along it.
The TLI is neither a timestamp nor a Raft election term. PostgreSQL [continues the same timeline after ordinary crash recovery but creates a new one when archive recovery ends](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5974-L5999).

Suppose standby B promotes after replaying A's WAL through `0/16000E0`. A had flushed additional WAL that B never received.
The following branches are illustrative. The two records after the fork have the same end LSN but different contents.

```mermaid
flowchart LR
    P["Last common checkpoint"] --> F["Shared history on TLI 1 ends at 0/16000E0"]
    F --> A["A stays on TLI 1: record X ends at 0/1600120"]
    F --> B["B starts TLI 2: record Y ends at 0/1600120"]
    B --> C["B continues on TLI 2"]
```

PostgreSQL [writes the parent and switch position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6011-L6022) into the new timeline's history.
In this example, `00000002.history` would contain a line like this, using the [tab-separated history format](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L6-L22):

```text
1	0/16000E0	no recovery target specified
```

The `1` identifies the parent. The filename identifies the child. The switch LSN marks the end of their common prefix.
The [first eight hexadecimal digits of each WAL segment filename identify its timeline](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlog_internal.h#L165-L171).
With 16 MiB segments, the two branches can therefore retain `000000010000000000000001` and `000000020000000000000001` in the same archive.
Preserve [history files alongside the segments](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L1434-L1442).

For `pg_rewind`, A is the target and B is the source:

- **A ends at the fork:** A is a direct ancestor. [No rewind is needed despite different TLIs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L431-L446).
- **A extends past the fork:** A has a divergent suffix. Preserve A's WAL for [block identification](#what-pg_rewind-repairs), even if B is now much further ahead.
- **A and B report the same TLI:** [Stock `pg_rewind` skips repair](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L373-L378). This is not a byte comparison. If independent writers reused an ID, do not assume the files match.

**Design implication:** A higher TLI does not confer write authority. Raft selects the authoritative history. PostgreSQL needs an unambiguous fork for recovery.
Test concurrent promotion attempts with the archive unavailable. A failed election need not create a new WAL branch.

**Sources:** `xlog.c`, `timeline.c`, `xlog_internal.h`, `backup.sgml` and `pg_rewind.c`, linked above.

## 8. Choosing a rejoin method

**Proposal:** Fence the old primary first. Preserve its WAL, checkpoint and timeline history. Establish the selected branch before comparing costs.
Measure time until the node can safely participate again separately from the time until the new leader accepts writes.

| State of the returning node | Rejoin method |
| --- | --- |
| Compatible data directory and available WAL | Follow the selected timeline and replay missing WAL. |
| Extra received WAL on a standby, no rejected changes applied | Verify the [replay position and ancestry](#can-a-heartbeat-undo-the-old-leaders-wal) before switching. |
| Divergent files, identifiable fork and all [rewind prerequisites](#what-pg_rewind-repairs) met | Estimate rewind and rebuild costs. Select the faster safe method within the leader's I/O budget. |
| Missing evidence, unsupported divergence or failed repair | Restore a trusted base backup and catch up. |

`pg_rewind` repairs a copy to follow a source. It does not roll back to an arbitrary time.
For that task, [point-in-time recovery uses an earlier base backup and continuous WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L515-L529) up to a [chosen recovery target](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/backup.sgml#L1345-L1352).

### Q12. Limit the cost of divergence

Stop admitting new writes when authority is lost. Evaluate a second control that slows admission as the uncommitted WAL suffix grows.
For one verified history, measure the byte distance from the Raft commit boundary to the local insertion position.
Apply backpressure before page modification, outside critical sections. Reserve capacity for work already in progress and records needed to restore progress.

At 200 MiB/s, five seconds of continued generation adds about 1,000 MiB of WAL. This is **not** a bound on rewind I/O.
The [target scan starts at the preceding checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L481-L489).
Existing lag and outstanding work also count. The new primary can generate much more WAL during the outage, increasing replay time even if A stops immediately.

### Q13. Estimate rewind versus rebuild

PostgreSQL [estimates bytes for complete files, file extensions and selected blocks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/filemap.c#L500-L535).
With progress reporting enabled, it [reports the estimate after planning and before copying](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L495-L523).
The scan and file inventory have already cost time at that point. Avoid charging those costs twice when choosing the remaining work.

```text
Rewind time = inventory + target WAL scan + selective copy + sync + source WAL replay and catch-up
Rebuild time = base backup transfer and restore + sync + source WAL replay and catch-up
```

For example, copying 100 GiB of scattered blocks at 50 MiB/s takes about 34 minutes.
Copying 1 TiB sequentially at 800 MiB/s takes about 22 minutes. These hypothetical rates exclude scan, sync and replay.
Fewer transferred bytes need not mean faster recovery. Repeated updates to a small set of pages can favor rewind instead.

Benchmark hot-page updates, scattered writes and relation rewrites. Record scan bytes, distinct blocks, network bytes, source I/O, foreground latency and replay rate.
Include an archive outage and a leader that continues writing. If replay cannot exceed ongoing WAL generation, neither estimate guarantees catch-up.
Use [the three implementation precedents](#6-when-the-leader-loses-its-history) to compare repair, bootstrap and prevention of divergent writes.

**Sources:** `backup.sgml`, `pg_rewind.c`, `filemap.c` and the [recovery evidence](#6-when-the-leader-loses-its-history). The cost model is a proposal, not measured performance.
