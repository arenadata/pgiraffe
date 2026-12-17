# When PostgreSQL changes a page and emits WAL

**PostgreSQL 18.0 changes an ordinary heap page in shared memory before inserting the WAL record for that change.**
The write-ahead rule orders durable WAL before the corresponding permanent buffer write. It does not order WAL before CPU stores.
PostgreSQL specifies [both the disk rule](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/README#L407-L418) and [the in-memory sequence](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/README#L439-L469).

In Raft, a replica [applies committed entries](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/node.go#L89-L96).
It can [compact the applied prefix later](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/storage.go#L265-L276).
Replacing a conflicting, uncommitted suffix is a different operation. That is the difficult case for PostgreSQL.

## 1. One logged heap insert

Assume a permanent table, physical replication, working durable storage and a normal insert without `ON CONFLICT`.
H denotes the end of the heap record. C denotes the end of the later transaction commit record.

```text
Backend:  lock page | change bytes | mark dirty | insert WAL H | stamp H | unlock
                                                                             |
          +------------------------------------------------------------------+
          |  Page writer can now flush local WAL through H and write the page.
          |  The transaction can still be open. It might never commit.
          |
          +  Backend can maintain indexes, run more statements, then commit at C.
```

These are two possible continuations. Neither requires the other to run first.

1. The executor [inserts the table tuple before its index entries](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/executor/nodeModifyTable.c#L1231-L1249).
   The [heap handler calls `heap_insert`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_handler.c#L242-L258).
2. The backend [acquires the target buffer](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2100-L2117).
   The allocator returns it [pinned and exclusively locked](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/hio.c#L437-L449).
3. In a critical section it [places the tuple, clears visibility information if necessary and marks the buffer dirty](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2127-L2155).
   [`PageAddItem` chooses the actual slot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/hio.c#L57-L76).
   [Dirty marking sets flags](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L2947-L2982). It does not write the file.
4. The record [uses that slot number](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2176-L2189).
   PostgreSQL [registers the buffer and tuple data, inserts the record, stamps H and unlocks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L2206-L2235).
   A full-page image can capture the modified page. The image decision can still use the [previous page LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xloginsert.c#L603-L621).
5. Inside `XLogInsert`, PostgreSQL [assembles the record and returns its end position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xloginsert.c#L514-L529).
   It [reserves WAL space](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L859-L870) and [copies the record into WAL buffers](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L908-L930).
   H identifies a position. It is not a local flush receipt or a quorum acknowledgement.

**Why dirty first?** A checkpoint can [skip a clean buffer without taking its content lock](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3930-L3937).
If the change comes after that check, the checkpoint redo point precedes the new WAL record. Recovery can reconstruct the change.

**Why can the writer not flush the new bytes with the old LSN?** It [takes a shared content lock](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L3959-L3968), which conflicts with the exclusive lock.
An error in the [critical section requires PANIC](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/README#L442-L446), not an ordinary SQL rollback that leaves unlogged shared bytes behind.
For a permanent buffer, `FlushBuffer` [reads the current page LSN and forces local WAL through it](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4318-L4348) before [issuing the page write](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4367-L4374).
It checks neither the transaction outcome nor a remote majority.

## 2. Other physical changes

- **UPDATE:** PostgreSQL [places the new version and changes the old version's `xmax` and `t_ctid`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L4080-L4094).
  It [marks the affected buffers dirty, emits the update record and stamps both pages before unlocking](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam.c#L4112-L4147) if the versions occupy different pages.
- **B-tree leaf without a split:** The backend [inserts and marks dirty](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/nbtree/nbtinsert.c#L1274-L1285) before [WAL insertion and the LSN update](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/nbtree/nbtinsert.c#L1389-L1399).
  A [split can require multiple independently replayable records](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/README#L471-L483).
- **Sequence refill:** PostgreSQL can [log a future value, then install a different current value](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/commands/sequence.c#L822-L858). WAL is a recovery description, not a transcript of every memory change.
- **Bulk writes to new relations:** The [bulk writer bypasses shared buffers](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/bulk_write.c#L4-L17).
  It can [log pages and write through the storage manager directly](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/smgr/bulk_write.c#L253-L309).
  A check in `FlushBuffer` alone cannot protect every file.

## 3. When another transaction can see the row

See [commit replication](commit-replication.md) for a worked LSN calculation, two concurrent transactions and a proposed three-node Raft exchange.

An ordinary MVCC reader can inspect a changed page without seeing the inserted row in its query result.
It [rejects an inserting transaction that was active in its snapshot and checks the transaction outcome](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1063-L1083).
An older snapshot can continue to exclude the row after commit.

**An LSN is a byte position, not an MVCC visibility threshold.**
On the primary, PostgreSQL [collects active transaction IDs for the snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2304-L2324).
It tests the inserting XID against [snapshot bounds](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1870-L1885) and [the active XID list](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1925-L1927).
For example, T1 inserts a row and stays open. T2 inserts a different row and commits.
A new snapshot in T3 can see T2's row but not T1's, even though both heap records precede T2's commit record.
The same distinction applies if Raft has committed that entire physical prefix.

On the normal synchronous path, the backend:

1. [Emits the separate commit record C](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1442-L1455).
2. [Flushes local WAL and marks the transaction committed in `pg_xact`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1492-L1509).
3. [Waits for synchronous replication if required, still active and holding locks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557).
4. [Leaves the array of active transactions](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2384-L2389). A fresh snapshot can now see the row.

The order helps, but [a user can cancel the wait after local commit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325).
Delaying the client reply alone is insufficient. See [prepared transactions and fresh reads](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## 4. A three-node failure

Let A lead B and C. Here H is the heap record; X is the SQL transaction. Consider two different histories:

1. **The majority has H but no SQL commit record for X.** The chosen log can contain H forever.
   Recovery can [recreate the tuple at its logged offset](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L482-L505).
   For an ordinary unfinished transaction, [MVCC hides the row without a committed inserting XID](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1063-L1074).
   Committing a **physical record** in Raft does not commit the **SQL transaction**. No log rollback is necessary here.
2. **Only A has H and X's commit record.** A wrote the page locally, lost contact and crashed. B and C elect B and choose a different suffix.
   Stock [crash recovery can read local WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3599-L3600), [apply the records](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1827-L1841) and [restore X's committed status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6157-L6163).
   A must not serve that state. Deleting its WAL suffix cannot undo the page or [checkpointed transaction status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/clog.c#L933-L946).
   Worse, [ordinary block redo can skip a page with an equal or higher LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogutils.c#L408-L424). An LSN alone cannot identify the branch.

## 5. Design implications

**Proposal:** Treat the leader's physical changes as provisional work. Preserve PostgreSQL's short page-lock interval.
Do not wait for a network majority inside `XLogInsert`. Stream complete records while transactions run.
This also permits a long transaction to replicate more dirty pages than fit in shared buffers before SQL commit.

- **Publication:** Require the selected Raft prefix to include the transaction decision before another transaction can see it or the client receives success.
  If authority is lost after local commit, stop serving that state. A normal abort is no longer available.
- **[Committed-only replay](../../architecture/speculative-replay.md#5-read-scaling-and-failure-tests) (one proposal):** Apply only complete records from the selected committed history on a compatible base. An unknown boundary means wait, not end of WAL.
- **Old leader:** [The rejoin policy](../../decisions/former-primary-rejoin.md) requires isolation and offline rewind for divergent files, or a rebuild when rewind is unsafe.
  Preserve the WAL and timeline evidence. A more restrictive design could hold page writes behind consensus.
  It must also cover transaction status, bulk writes and checkpoints, and must make progress under buffer pressure.

[PolarDB](../existing-solutions/polardb.md#3-sql-visibility-and-page-writes) illustrates the page-write check.
[Neon](../existing-solutions/neon.md#5-recovery-and-bootstrap) illustrates selecting history and bootstrapping compute.
[BiHA](../existing-solutions/biha.md#6-repair-and-restore) documents heartbeat-only trimming and rewind, not arbitrary rollback by truncation.

The same constraint applies if a separate consensus log stores WAL positions. It changes how nodes agree on history, not how PostgreSQL creates it.
This is a source trace and a design proposal. No cluster experiment or performance measurement was run.
