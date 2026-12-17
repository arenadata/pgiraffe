# Can a PostgreSQL page reach disk before quorum?

## 1. Findings

**Yes. A primary can persist a changed page before the transaction issues SQL `COMMIT`.**
For a permanent shared buffer, PostgreSQL 18.0 requires local WAL through the page LSN before the file write.
It does not require a standby acknowledgement. Even a clean shutdown can write the page.

```mermaid
flowchart TD
    P["A changes a page and inserts WAL at H"] --> D["Dirty page unlocked"]
    D --> E["Backend needs a victim"]
    D --> B["Background writer selects page"]
    D --> C["Checkpoint selects page"]
    E --> F["FlushBuffer ensures local WAL through H"]
    B --> F
    C --> F
    F --> W["Write relation file"]
    W --> S["Sync file at checkpoint or locally"]
    P -.-> R["Replication to B and C can still be stalled"]
```

The [three write paths](#2-when-a-dirty-page-can-leave-memory) converge before the [file write and sync](#3-from-local-wal-to-durable-data).
The [partition example](#4-what-survives-a-partition) explains why an invisible row can still require repair.
[Promotion](#5-what-postgresql-promotion-does) changes the standby's role and timeline. It does not choose the winner or stop the former primary.
The [design decision](#6-implications-for-rejoin) concerns how to reuse that primary's files.

**Scope:** Source trace of PostgreSQL 18.0 at `3d6a828938a5fa0444275d3d2f67b64ec3199eb7`, with `fsync=on` and reliable storage.
Here *speculative* means that the page contains a change beyond a proposed Raft-committed prefix.
It does not mean PostgreSQL's speculative insertion for `ON CONFLICT`. No Raft code, runtime tests or complete storage audit are assumed.

## 2. When a dirty page can leave memory

Consider a logged heap insert on A. The backend [changes the page and marks it dirty](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2127-L2155).
It [inserts WAL, stamps the page with the record end H and releases the buffer](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2228-L2237).
The transaction can stay open. The [buffer lock protects the interval before the stamp](wal-emission.md#1-one-logged-heap-insert), not the transaction's lifetime.

| Trigger | How the page reaches `FlushBuffer` |
| --- | --- |
| Backend eviction | A backend [needs a replacement buffer](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L2059-L2071). It [pins the candidate and checks for dirtiness](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L2359-L2387). On the default path it [acquires a shared content lock and calls `FlushBuffer` directly](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L2407-L2444). |
| Background writer | Its [cleaning scan uses `SyncOneBuffer` with `skip_recently_used=true`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3839-L3843). A dirty page with no pins and zero usage count [can pass the check and be written](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3938-L3968). |
| Checkpoint | `BufferSync` [selects dirty permanent pages for a normal checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3356-L3366), [marks their descriptors](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3384-L3409) and [calls `SyncOneBuffer` without skipping recently used pages](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3540-L3555). |

These are possible writes, not guarantees. For example, [another writer can clean the buffer first](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4294-L4300).
Disabling the background writer would still leave eviction and checkpoints. None of these paths compares H with a remote commit boundary.

**Sources:** `heapam.c`, `bufmgr.c` and the [WAL emission trace](wal-emission.md).

## 3. From local WAL to durable data

On the primary, `FlushBuffer` [reads the page LSN under the buffer header lock](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4318-L4328).
This is the [permanent buffer check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4347-L4348):

```c
	if (buf_state & BM_PERMANENT)
		XLogFlush(recptr);
```

[`XLogFlush` can return immediately if the local flush position already covers H](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L2787-L2802).
During redo that function instead updates the minimum recovery point. This trace concerns a writable primary.

1. **Write the relation file.** [`FlushBuffer` calls `smgrwrite` with `skipFsync=false`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4367-L4374).
   The [single-block wrapper](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/storage/smgr.h#L130-L135) uses the [storage manager dispatch](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/smgr.c#L791-L798).
   The [disk implementation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/smgr.c#L139-L147) calls [`FileWriteV`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/md.c#L1094-L1101), which [issues `pg_pwritev`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/file/fd.c#L2289-L2296).
   A successful write can leave data in the operating system cache. It does not by itself establish power-loss durability.
2. **Register the sync.** The writer [registers the dirty relation segment](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/md.c#L1137-L1138).
   If it cannot queue the request, it [calls `FileSync` itself](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/md.c#L1484-L1516).
3. **Complete queued syncs.** The checkpoint [processes pending sync requests after writing buffers](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L7564-L7576).
   The [request dispatcher](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/sync/sync.c#L410-L419) selects the [disk handler](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/sync/sync.c#L95-L101).
   It [syncs the file](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/md.c#L1909-L1916) through [`pg_fsync`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/file/fd.c#L2349-L2366).

**Consequence:** Even if the operating system delays the write, PostgreSQL has a path to durable data without consulting replication progress.
The [synchronous replication wait](commit-replication.md#4-what-postgresql-does-at-commit) runs elsewhere, during SQL commit.

**Sources:** `bufmgr.c`, `xlog.c`, `smgr.h`, `smgr.c`, `md.c`, `fd.c` and `sync.c`, linked above.

## 4. What survives a partition

This is a possible execution inferred from [page selection](#2-when-a-dirty-page-can-leave-memory) and [file sync](#3-from-local-wal-to-durable-data), not a measured incident.

1. A, B and C share a committed prefix ending at P. A loses contact with both peers.
2. An in-flight statement on A inserts a row. Its heap WAL ends at H beyond P. The session pauses before SQL `COMMIT`.
3. A checkpoint starts after the insert. It can write and sync this page after flushing local WAL through H. Neither follower has H.
4. B and C select a history without H. A returns. The [row was invisible to ordinary readers](commit-replication.md#3-one-wal-prefix-two-transaction-outcomes), but its bytes and page LSN can remain in A's file.

**Stopping A is not an undo operation.** During normal primary shutdown, PostgreSQL [requests an immediate shutdown checkpoint](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6667-L6681).
Even if the page was dirty only in memory at isolation, do not assume it remains so through shutdown.
Discarding WAL alone can also cause [replacement redo to skip an existing page with an equal or higher LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogutils.c#L408-L424).

If the chosen history **includes** H but lacks a commit for the ordinary transaction, the physical insert can remain.
[MVCC handles that unfinished transaction](wal-emission.md#4-a-three-node-failure). Repair addresses a rejected history, not every uncommitted SQL transaction.

**Sources:** `xlog.c`, `xlogutils.c` and the linked commit and WAL traces.

## 5. What PostgreSQL promotion does

PostgreSQL [provides `pg_ctl promote` and `SELECT pg_promote();`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L654-L660).
It [does not supply the failure detector that chooses when to initiate failover](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1456-L1462).
The operator or HA system must [prevent the former primary from acting as a second writer](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/high-availability.sgml#L1437-L1444).

**Promotion is the local change from standby to writable primary.** A running standby is already in recovery.
In the example, B can change roles while A remains isolated and C remains a standby.

1. **Request.** The SQL function [signals the postmaster and optionally waits for recovery to end](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogfuncs.c#L688-L731).
   The [postmaster signals the existing startup process](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/postmaster/postmaster.c#L3883-L3895). No restart is required.
2. **Finish replay.** Promotion does not freeze replay at the request LSN. Recovery [can still consume previously streamed WAL in `pg_wal`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3964-L3977).
   The [last replayed record determines the end position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1525-L1532).
3. **Branch.** A [standby requests archive recovery internally](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1091-L1102), even when it receives WAL by streaming.
   The [new timeline selection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5987-L5992) starts here:

```c
	newTLI = endOfRecoveryInfo->lastRecTLI;
	if (ArchiveRecoveryRequested)
	{
		newTLI = findNewestTimeLine(recoveryTargetTLI) + 1;
		ereport(LOG,
				(errmsg("selected new timeline ID: %u", newTLI)));
```

PostgreSQL [records the fork at `EndOfLog`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6011-L6022).
This differs from [ordinary crash recovery on the same timeline](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5974-L5986).
If A stays on timeline 1 and B creates timeline 2, the two histories are distinguishable without restarting A.
The [fork position](commit-replication.md#7-how-timelines-identify-a-fork), not the ID change alone, determines whether A has divergent WAL.

**Sources:** `high-availability.sgml`, `xlogfuncs.c`, `postmaster.c`, `xlogrecovery.c` and `xlog.c`, linked above.

## 6. Implications for rejoin

**[The rejoin policy](../../decisions/former-primary-rejoin.md):** Keep A fenced, preserve its WAL and timeline history, then stop it.
Use [rewind if the files diverged and repair is possible; otherwise rebuild](commit-replication.md#8-choosing-a-rejoin-method).
Keep a compatible direct ancestor on the ordinary catch-up path. Stock `pg_rewind` [requires a stopped target](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L762-L770).
Its ability to [finish crash recovery in single-user mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L321-L341) needs separate review before introducing a mandatory Raft replay limit.

**Two independent requirements for the proposed protocol:**

- **On B:** Establish the selected prefix before promotion. Enforce it for streaming, archive and local replay, including the final read after the trigger.
  If B has already applied a rejected suffix, a new timeline cannot undo it. [Neon's history selection](../existing-solutions/neon.md#3-election-and-fencing) is relevant here.
- **On A:** A visibility check cannot keep files clean. [BiHA's documented repair process](../existing-solutions/biha.md#6-repair-and-restore) illustrates the repair approach.
  [PolarDB's page-write checks](../existing-solutions/polardb.md#3-sql-visibility-and-page-writes) illustrate prevention. A check only at checkpoint selection would miss the other [write paths](#2-when-a-dirty-page-can-leave-memory).

**Q14 remains open for a modified server:** Could a restart and bounded replay replace rewind?
The stock paths above disprove the assumption that speculative state stays in memory.
A prevention design would also need to prove progress under buffer pressure, handle shutdown and cover [writes outside shared buffers](wal-emission.md#2-other-physical-changes).
This focused trace does not establish that broader guarantee.

**Sources:** `pg_rewind.c`, [write paths](#2-when-a-dirty-page-can-leave-memory), [promotion](#5-what-postgresql-promotion-does) and the three linked studies.
