# Q17: Can ReadIndex and PostgreSQL MVCC hide speculative replay?

**Yes for a protected view in principle. Extra transaction IDs alone cannot protect an unrestricted PostgreSQL standby.**
The follower needs two guarantees. It must include all decisions covered by the read barrier. It must exclude every effect that consensus can still reject.
The [standby experiment](#4-two-postgresql-180-experiments) shows why the second guarantee extends beyond tuple visibility.

**Recommendation for follower reads:** Keep the [leader-authorized horizon](#1-what-a-fresh-read-needs) in WAL units.
Keep the CSN patch out of the initial PostgreSQL changes. [The lookup comparison](#6-does-readindex-need-the-csn-patch) explains what a bare LSN cannot answer.

```mermaid
flowchart LR
    A["Leader confirms ReadIndex R and publication through S"] -.-> B["Follower verifies history and protects the view"]
    B --> C{"Any commit replayed after S?"}
    C -->|No| D["Native recovery snapshot"]
    C -->|Yes| E["Exclude the complete set of later commit trees"]
    E -->|Complete| F["Native heap checks"]
    D --> F
    E -->|Missing evidence| G["Wait or retry"]
```

For example, B must acknowledge durable WAL even if replay must wait.
A can commit a current-term entry when a [quorum holds matching durable WAL copies](raft-state-mapping.md#3-messages) through that entry.
When B receives a query, A confirms authority and returns a minimum position R after publication through the selected snapshot position S.
B checks the history, protects the physical state at S and executes the query locally. A WAL acknowledgement alone cannot authorize this read.

The [XID alternatives](#2-which-ids-can-the-design-reuse) require [physical protection](#3-where-an-id-filter-fails).
See [precedents and validation](#5-precedents-and-next-decision), the [snapshot algorithm](#7-build-the-snapshot-once)
and the [in-memory speculative transaction list](#8-in-memory-speculative-transaction-list).

## 1. What a fresh read needs

[Ongaro §6.4, pages 72–73](https://web.stanford.edu/~ouster/cgi-bin/papers/OngaroPhD.pdf#page=90) lets a follower ask the leader for a read index.
The leader must first have committed a current-term entry. It samples its commit index after the request and confirms authority with a quorum.
The follower waits for application and executes locally. This works in [canonical Raft](https://raft.github.io/raft.pdf#page=4) because application never exceeds commitment.
The [speculative design](speculative-replay.md) removes that assumption.

Use the following positions on one verified log history. Each position denotes a complete WAL record end, not a transaction number.

| Symbol | Meaning | Scope |
| --- | --- | --- |
| R | Minimum committed prefix from a fresh `ReadIndex` response | Request or batch already waiting |
| C | Highest matching prefix this follower knows is committed | Follower |
| P | Last record whose physical redo completed | Follower |
| S | Prefix whose complete SQL effects the new snapshot can safely read | Pinned reader view |

```text
Example record ends, not byte counts
                    R         S = C          P
                    100        120          140
                     |----------|------------|
                     required   readable     speculative
```

Require `R <= S <= min(C, P)`. The inequalities are necessary, not sufficient.
Every query path must return the answer for S, even while replay continues. An open transaction at S stays invisible.
A later commit cannot change an existing Repeatable Read snapshot. Physical effects beyond S must not alter that answer.
These are logical roles, not a requirement for four new shared variables.

**Proposed read protocol:**

1. Route a new read-only request to B. Before acquiring its SQL snapshot, request R from A with a unique request context.
2. Verify the response, group, configuration and matching history. A valid proof for R can advance B's known committed floor through R.
   Never authorize a later request with an earlier heartbeat. Do not equate the current election term with the term of the entry at R.
3. Wait for B to finish replay and publication through at least R. Under synchronization with redo, choose S and pin the protected view.
   If a history replacement or restart invalidates that view, cancel and retry with a new barrier.
4. Take the snapshot before planning or accessing affected catalogs. Execute on B and return rows directly.
   If B cannot protect the view, wait, reject or retry on an authorized leader before returning rows. Never silently return stale data.
5. Release the pin when the snapshot ends. Obtain a new barrier for each new snapshot that promises freshness.
   Keep a fixed transaction snapshot fixed. Keep read-write transactions on the leader.

This is a freshness requirement for a new snapshot, not a claim of SQL serializability.
[PostgreSQL hot standby supports at most Repeatable Read](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/mvcc.sgml#L1851-L1861).
The leader still handles authority checks but does not scan the table or transmit the result. See [the read-load study](follower-reads.md).

## 2. Which IDs can the design reuse?

**Example.** XID 80 starts first and updates row A. XID 81 updates row B and commits at end LSN 100.
XID 80 commits at 140. B has replayed both decisions. Only 100 is certified. A reader with `R = S = 100` must see old A and new B.
A cutoff on XID numbers cannot admit 81 while excluding 80. Commit order, not allocation order, matters.

| Candidate | Representation | Result for the example |
| --- | --- | --- |
| Native snapshot with a replay gate | Stop before an uncertified commit or any earlier unsafe operation. | XID 80 remains in progress. Native MVCC hides its update. |
| Snapshot exclusion set | Track replayed but unpublished commit trees by history, commit end LSN and full XID. | Add 80 to the snapshot's in-progress set. Do not add 81. |
| Commit sequence number (CSN) | Map each transaction tree to its decision and commit end LSN. Compare with S. | `140 > 100` hides 80. `100 <= 100` admits 81. |
| Separate readable generation | Keep a committed copy or versioned storage separate from speculative redo. | Use the readable generation through 100. No speculative XID filter is needed there. |

### Native snapshot with exclusions

PostgreSQL 18.0 already [collects recovery XIDs in `subxip`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2381-L2402).
Commit redo [sets transaction status and expires the tree](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6175-L6191).
Expiration [updates the completion counter under `ProcArrayLock`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L4472-L4491).
The heap checks the snapshot for [inserting XIDs even with a committed hint, unless frozen](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1063-L1081)
and for [deleting XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1129-L1150).
This makes native row checks promising for retained versions.

**Proposed change:** Before recovery removes a tree from normal tracking, register its unpublished decision without a gap visible to snapshot acquisition.
Merge hidden trees with ordinary running XIDs when building a snapshot. Preserve the resulting set for that snapshot, even after C advances.
Do not modify `pg_xact` back and forth for each reader.

- Adjust `xmin` as well as array membership. The [range test runs first](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1870-L1885).
  Cover child XIDs and the [overflow path through `pg_subtrans`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1931-L1960). Retain the required parent data.
- Invalidate [snapshot reuse](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2095-L2119) when publication advances without another redo event.
  Update the protected horizon even when no reader is active. The next reader may still need old versions.
- Bound memory by stopping speculative replay before capacity runs out. Completed but hidden transactions can outnumber concurrent backends.
  A disconnect must not remove exclusions. Rebuild them from trusted state after restart or deny reads.
- Use epoch-aware XIDs within a history generation. An abandoned branch can reuse an XID or LSN. Do not reuse its mapping.
  Handle prepared transactions separately: [commit prepared uses the original two-phase XID](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6370-L6391).

### Commit end LSN as a CSN

An [April 2024 PostgreSQL proposal](https://www.postgresql.org/message-id/08da26cc-95ef-4c0e-9573-8b930f80ce27@iki.fi) uses the commit record LSN as a standby CSN.
Its goal was early standby startup. See the [March 2025 revision](https://www.postgresql.org/message-id/80f254d3-8ee9-4cde-a7e3-ee99998154da@iki.fi) and [CommitFest entry](https://commitfest.postgresql.org/patch/4912/).
This is not the PostgreSQL 18.0 recovery snapshot path cited above.

For the single WAL group, use the **end** of the commit record, already available to redo, as the ordering value.
Keep separate states for running, prepared and aborted transactions. A missing mapping is not proof of an old commit.
Define a trusted base for older rows and retain decision data until no protected view needs it.
This trades copying a potentially large exclusion set for lookup, retention and recovery work.
Neither method requires a new tuple header. Both need the physical protections below.

## 3. Where an ID filter fails

| Path | Verified PostgreSQL behavior | Required protection |
| --- | --- | --- |
| Cleanup and freezing | [Prune redo checks recovery conflicts before removing or freezing tuples](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L54-L78). | Stop before losing versions or XIDs needed by S. Canceling existing queries alone cannot help a future reader. |
| Index-only scan | [An all-visible page can skip the heap check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/executor/nodeIndexonlyscan.c#L161-L170). [Visibility-map redo handles this conflict](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L198-L209). | Protect the visibility map for S or force a safe access path. Heap checks alone cannot cover all plans. |
| DDL and catalogs | [Truncation and rewrites are not MVCC-safe](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/mvcc.sgml#L1835-L1849). Commit redo [invalidates caches and releases locks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6193-L6208) and can [delete files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6218-L6240). | Gate before the first unsafe effect, not just before transaction completion. Preserve catalog and physical state together. |

**Replay gate proposal.** Receive and flush WAL independently. Before executing a record beyond C, require proof that its entire redo preserves the protected view.
Default to waiting for commitment for unknown records, including extension WAL. Start with no exceptions. Add only proven cases.
An SQL `INSERT` is not a sufficient classification: its WAL can include index operations, full-page images and other effects.
Keep replay in order. Never skip a blocked record to execute a later one.
Protect existing readers against later conflicts, including after C advances. Delay redo or cancel affected readers before destroying their view.
Use [completed replay, not the end of the record currently being processed](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1980-L2021).

**Avoid a deadlock.** If B waits for commitment before replaying a record, A cannot wait for B's replay to establish commitment.
Use durable matching voter replies to establish C. Send C independently of client completion.
If the client contract requires remote application, wait for that separately after sending C.
This changes step 4 of [Q16](speculative-replay.md) for blocked records.

**Alternative without historical snapshots.** Pause at a record boundary, obtain proof through P and admit a batch of readers only when `R <= P <= C`.
Keep unsafe replay stopped while those views need protection. If the suffix loses the election, quarantine the copy instead.
This permits speculative work between batches but can starve reads during a partition. A separate committed installation avoids sharing the same files.

## 4. Two PostgreSQL 18.0 experiments

**Setup.** Stock PostgreSQL 18.0, one local primary A and one physical standby B on the same host.
Fresh `initdb --no-locale -A trust` in a private directory. Unix sockets only, ports 54461 and 54462.
Set `wal_keep_size=128MB`, `autovacuum=off`. Leave hot standby on and synchronous standby names empty.
Create the initial data on A. Use `pg_basebackup -R -X stream -c fast` to initialize B.
After each specified write, sample `pg_current_wal_flush_lsn()` on A and wait for `pg_last_wal_replay_lsn()` on B to reach it.
The sampled flush position is a synchronization point, not necessarily a transaction's exact end.
Both tests below describe the final run. No Raft code, faults, modified snapshots or timing measurements were involved.

### Old snapshot across three changes

Create `marker`, `d` and `t`, each with `i int primary key` and one row `(1)`.
In a separate session verify B is in recovery and both `d` and `t` contain one row.
Then run these statements in order:

```sql
-- B, persistent reader. Do not access d or t yet.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT pg_current_snapshot(), i FROM marker;

-- A, one transaction.
BEGIN;
SELECT pg_current_xact_id();
UPDATE marker SET i = 2;
DELETE FROM d;
TRUNCATE t;
COMMIT;

-- B, after replay catches up. Run in the old and a new session.
SELECT pg_current_snapshot(), i,
       (SELECT count(*) FROM d), (SELECT count(*) FROM t)
FROM marker;
```

The original snapshot was `753:753:`. A reported XID 753. Both sampled positions reached `0/300B298`.

| B reader | Snapshot | Marker | Rows in d | Rows in t |
| --- | --- | ---: | ---: | ---: |
| Original transaction | `753:753:` | 1 | 1 | 0 |
| New session | `754:754:` | 2 | 0 | 0 |
| Original session after `COMMIT`, new statement | `754:754:` | 2 | 0 | 0 |

The old snapshot preserved the old update and delete results. It did not preserve the truncated table.
The reader had not locked `t` before truncation. This is [documented PostgreSQL behavior](https://www.postgresql.org/docs/18/mvcc-caveats.html).
The transaction really committed on A. The test shows why an old snapshot alone cannot simulate a world where that transaction never committed.

### Index-only scan before and after vacuum

On A create `testscan(i int primary key)` and insert `generate_series(1,10000)`. Wait for B.
Run the following on B before vacuum and on both nodes after vacuum:

```sql
SET enable_seqscan = off;
SET enable_bitmapscan = off;
EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF)
SELECT i FROM testscan WHERE i = 5000;
```

On A run `VACUUM (FREEZE, DISABLE_PAGE_SKIPPING) testscan` outside a transaction. Check the plan on A.
Commit `INSERT INTO marker VALUES (3)` on A to force a subsequent WAL flush. Wait for B through `0/3172608`, then repeat its plan.
All three plans used `testscan_pkey` and returned one row. B reported `Heap Fetches: 1` before vacuum and `0` afterward. A reported `0` afterward.
An earlier trial without the extra committed write still reported one heap fetch on B. Sampling the flush pointer alone did not establish that all vacuum WAL had replayed.
The final result demonstrates a path that skips heap visibility checks. It does not demonstrate an incorrect result on stock PostgreSQL.

## 5. Precedents and next decision

**Vendor documentation.** [MongoDB's majority read example](https://www.mongodb.com/docs/manual/reference/read-concern-majority/) is the closest precedent.
A secondary applies a write at `t1` but serves the previous majority snapshot until `t5`.
[Replica status](https://www.mongodb.com/docs/manual/reference/command/replSetGetStatus/) distinguishes applied, committed and majority-readable progress.
[WiredTiger](https://www.mongodb.com/docs/manual/core/wiredtiger/) retains version history. [Linearizable reads](https://www.mongodb.com/docs/manual/reference/read-concern-linearizable/) still require the primary.
This demonstrates separate publication, not linearizable secondary reads over PostgreSQL WAL.

[Aurora PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora_replica_status.html) exposes receipt, application and oldest active storage-read positions.
These metrics do not establish speculative replay safety. [Shardman 17](https://postgrespro.com/docs/shardman/17/runtime-config-locks) documents clock-based CSNs.
The single group already has WAL order and does not need a synchronized clock for that purpose.

**Project comparison.** [BiHA](../research/existing-solutions/biha.md#3-three-different-thresholds) separates election and replication thresholds.
[Neon](../research/existing-solutions/neon.md#2-sql-and-page-server-progress) feeds committed WAL to the ordinary page-server path.
[PolarDB X-Paxos](../research/existing-solutions/polardb.md) checks consensus progress in the WAL path.
None establishes an unrestricted historical SQL view on a copy with a rejectable suffix.

**Proposed verification before implementation.** Model three voters, two transactions committing out of XID order, a destructive record and two overlapping readers in TLA+.
Allow delayed commit notices, term changes, crash after redo, suffix replacement, lost exclusion state and stalled application.
Check that each successful read has a matching committed view at or after its barrier, with no missing or rejected effects.
Check progress separately when a majority can flush but replay is gated.
Require a trusted base or repair after divergence; snapshot filtering does not repair files.

Compare committed-only replay, the gated hybrid and a separate reader under the [same workloads](follower-reads.md#4-what-offloading-can-and-cannot-save).
Measure the share of WAL replayed early, time blocked at the first unsafe record, exclusion-set size, canceled queries, read latency and write latency.
If the gate usually stops at the first commit, the extra metadata may buy little over committed-only replay.

## 6. Does ReadIndex need the CSN patch?

**No new counter is necessary. A bare LSN is insufficient after speculative commit replay.**
The question for a tuple is: did its inserting or deleting transaction commit by S on this history?
The leader supplies S once per snapshot. The follower must associate each relevant XID with the correct side of S.
This is only one part of visibility. Native MVCC must still resolve transaction status, locks and tuple versions.

### What the patch adds

The [original proposal](https://www.postgresql.org/message-id/08da26cc-95ef-4c0e-9573-8b930f80ce27@iki.fi) calls the commit record's LSN a CSN.
The new component is an XID lookup table. Line numbers below count from the first line of each raw attachment.

1. [V1, lines 284–300 and 925–945](https://www.postgresql.org/message-id/attachment/159024/v1-0001-Use-CSN-snapshots-during-Hot-Standby.patch) records the commit LSN for the transaction and its committed children.
   The [original caller passes the record end for ordinary and prepared commits](https://github.com/postgres/postgres/blob/88620824c2a62376e224c4b595b9fe69fb858978/src/backend/access/transam/xact.c#L6334-L6350).
2. [V1, lines 196–200 and 327–358](https://www.postgresql.org/message-id/attachment/159024/v1-0001-Use-CSN-snapshots-during-Hot-Standby.patch) addresses a `pg_csn` page and slot by XID.
   An 8 KiB page holds 1,024 eight-byte positions. Direct addressing avoids scanning the running-XID list.
   A lookup can still incur locking and a page read. [V2, patch 3, lines 306–337 and 3441–3461](https://www.postgresql.org/message-id/attachment/163893/v2-0003-Use-CSN-snapshots-during-Hot-Standby.patch) retains this lookup.
   [V2, patch 6, lines 26–77](https://www.postgresql.org/message-id/attachment/163896/v2-0006-Add-a-small-cache-to-Snapshot-to-avoid-CSN-lookup.patch) adds two small per-snapshot caches for repeated XIDs.
3. [V1, lines 2066–2092](https://www.postgresql.org/message-id/attachment/159024/v1-0001-Use-CSN-snapshots-during-Hot-Standby.patch) takes the snapshot boundary from **local** recovery progress.
   [V1, lines 3292 and 3309–3312](https://www.postgresql.org/message-id/attachment/159024/v1-0001-Use-CSN-snapshots-during-Hot-Standby.patch) tests an in-range XID in `XidInMVCCSnapshot`:

```diff
+		if (csn != InvalidXLogRecPtr && csn <= snapshot->snapshotCsn)
+			return false;
```

Here `false` means “not in progress for this snapshot”, not “the tuple is visible”.
Applying this patch unchanged would still use local progress rather than the leader's authorized horizon.
Replacing `snapshotCsn` alone also fails: the [earlier `xmin` test](https://github.com/postgres/postgres/blob/88620824c2a62376e224c4b595b9fe69fb858978/src/backend/utils/time/snapmgr.c#L1855-L1877) can bypass the lookup.
If local `xmin` has passed 80, an older S cannot hide XID 80 by that comparison alone.
Protect compatible XID bounds, decisions and [physical versions](#3-where-an-id-filter-fails) for the lifetime of the view.

### Why PostgreSQL 18 cannot already answer this lookup

The [heap tuple holds XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/htup_details.h#L122-L132).
The [page LSN identifies the last page change](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/storage/bufpage.h#L159-L164), not the transaction's decision.
[Commit timestamps](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/commit_ts.c#L49-L61) contain time and origin, not WAL position.

[`TransactionIdGetCommitLSN()`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/transam.c#L368-L405) supplies a flush guarantee, not an exact commit position.
PostgreSQL [groups XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/clog.c#L91-L96):

```c
#define CLOG_XACTS_PER_LSN_GROUP	32	/* keep this a power of 2 */
```

It [keeps the largest supplied LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/clog.c#L710-L716),
[reads individual status but a shared LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/clog.c#L745-L755)
and [zeros these LSNs on page reload](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/slru.c#L561-L564).

**Source-derived counterexample, not a measurement.** XIDs 80 and 81 share group 64–95.
Assume the page stays resident, no later group update occurs and both lookups miss the backend cache after replay through 140.

| XID | Exact commit end | Group LSN | Committed by S = 100? |
| --- | ---: | ---: | --- |
| 81 | 100 | 140 | Yes |
| 80 | 140 | 140 | No |

Testing the group LSN against S hides both. Treating an invalid LSN after reload as an old commit can expose both.
Neither result is correct. [Section 7](#7-build-the-snapshot-once) moves the distinction to snapshot construction instead of an extra per-tuple lookup.

**Sources:** [V1 attachment](https://www.postgresql.org/message-id/attachment/159024/v1-0001-Use-CSN-snapshots-during-Hot-Standby.patch), [V2 lookup](https://www.postgresql.org/message-id/attachment/163893/v2-0003-Use-CSN-snapshots-during-Hot-Standby.patch), [V2 cache](https://www.postgresql.org/message-id/attachment/163896/v2-0006-Add-a-small-cache-to-Snapshot-to-avoid-CSN-lookup.patch); `xact.c`, `snapmgr.c`, `htup_details.h`, `bufpage.h`, `commit_ts.c`, `transam.c`, `clog.c` and `slru.c` above.

## 7. Build the snapshot once

**Design proposal, restricted to fresh follower reads.** Let the leader return one request-bound, history-qualified end LSN `S`.
For the simplest protocol, set `S = R` after the leader confirms authority and completes SQL publication through R.
Do not return a lower horizon to avoid waiting. A maximum published LSN with gaps is not a complete prefix.
The leader must [protect subsequent dependent writes](pipelined-writes.md) too.

**Concurrent writes.** Sample R after the read arrives. Do not wait for all running transactions or keep moving R as writes finish.
If X's decision follows R, the reader can omit X even if X finishes during the authority check.
If X's decision is already within R, canonical `ReadIndex` covers X even if its client has not received a reply.
The [leader-first rule](../reviews/commit-replication-recheck.md#1-disposition-of-cr1cr8) adds a publication wait only for gaps through that fixed target.
Raft itself needs authority confirmation and application at the serving replica, not SQL publication on the leader.
Removing the latter wait requires protecting later leader reads and dependent writes against publication gaps.
See [Q18 and Q19](publication-and-promotion.md) for out-of-order publication and the separate DDL lock case.

There are two ways to avoid a general XID-to-CSN log:

1. **No decision replay beyond S.** If the follower can take the snapshot at S, use ordinary recovery MVCC.
   The reader must pin it before later publication. A snapshot taken at P cannot be moved backward by changing a number.
   This path can also allow proven-safe early work that leaves all later transactions in progress.
2. **Commit decisions already replayed beyond S.** At snapshot creation, combine the running XIDs at P with the committed transaction trees in `(S, P]`.
   Keep these exclusions private to the snapshot. This preserves the speculative case where the follower has already set local commit status.
   Use the [same physical restrictions](#3-where-an-id-filter-fails) as the first path.

For the second path, record a bounded queue in replay order: `(commit end LSN, top XID, committed child XIDs)`.
Use an epoch-aware identity and scope the queue to one history. PostgreSQL already [passes the end LSN and the correct ordinary or prepared XID to commit redo](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6370-L6386).
It also [has the child list at that point](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6186-L6191).
The queue is new transient metadata. It indexes only the relevant suffix, in WAL order, not every XID in the database.

**Example for retained heap versions.** A reader gets `S = 100`. At `P = 140`, XID 81 committed at 100 and XID 80 at 140.
Only 80 goes into the extra exclusion set. If 80 inserted a row, hide it. If 80 deleted a row, keep the old version visible.
If another reader later gets `S = 140`, do not exclude 80 from that reader on this account. The first snapshot must not change.

**Correctness conditions.** Synchronize snapshot capture with commit redo. Never let a transaction disappear from the running set before the queue covers it.
Preserve `xmin`, overflow handling and cache invalidation as described in [section 2](#2-which-ids-can-the-design-reuse).
Evict only when no admissible new request needs that range and existing snapshots own their exclusions.
After restart, a history change or lost coverage, refuse the fast path. Reconstruct from retained decision records or obtain a newer safe view.
Stop speculative replay before hitting the bound. Never drop a required exclusion.

**Lookup cost, not a benchmark.** Building exclusions scans the relevant commit trees once per snapshot.
Native [XID range checks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1870-L1885) remain constant work.
In-range recovery checks [search `subxip`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1931-L1960).
The [array search uses vector or scalar comparisons](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/port/pg_lfind.h#L147-L190).
Worst-case work grows linearly with the array length. A large speculative gap can therefore make the native path expensive.
Compare snapshot construction and per-tuple checks separately for increasing numbers of hidden XIDs, including child XIDs.
Consider an indexed lookup only if these measurements justify it. Neither design needs a leader call or a WAL scan per tuple.

**Sources:** `xact.c`, `snapmgr.c`, `pg_lfind.h` above; [Q17 physical limits](#3-where-an-id-filter-fails) and [publication gaps](../reviews/commit-replication-review.md#cr2-blocker-for-fresh-reads-a-later-publication-can-hide-an-earlier-gap).

## 8. In-memory speculative transaction list

**Review status:** [The second challenge](../reviews/commit-replication-recheck.md#2-new-challenges-and-controls) identifies additional requirements for admission, capacity, snapshot transfer and promotion.
The proposed transitions below still need verification against those schedules.

**Proposed design for a readable follower.** Keep one bounded list in shared memory per physical WAL history.
Use a FIFO queue in commit record order. Start with a contiguous ring buffer and linear search in native snapshots.
Short lists are a workload hypothesis. The design must remain correct when that hypothesis fails.

The list tracks **locally replayed commits that a new reader might still need to hide**.
It can include transactions already committed by Raft but not yet published on the leader.
Ordinary running transactions stay in PostgreSQL's recovery tracking. No list entry constitutes a quorum acknowledgement.

### 8.1 State and invariant

| State | Owner and meaning |
| --- | --- |
| History generation | Identifies the verified local history. Invalidate the list on replacement. A normal election need not replace the history. |
| `F` | Oldest snapshot end LSN still supported by the list. Initialize at a trusted, readable base. |
| `P` | Completed physical replay end from [section 1](#1-what-a-fresh-read-needs). Capture it consistently with the list. |
| Head, tail, used bytes | Bound storage, including child XIDs. Only complete entries are visible to readers. |
| Entry | Commit record end LSN, epoch-aware top-level XID, child count and committed child XIDs. Keep each tree together. |
| Reader copy | Fixed horizon `S` and a private recovery snapshot with the required exclusions. No pointers into the ring. |

**Invariant:** For every commit in `(F, P]`, the list contains the complete committed XID tree exactly once.
Entries increase by record end LSN, not by XID. Non-commit WAL can advance P without adding entries.
An empty list does not prove that `F = P` or that the history is safe.
The [physical replay gate](#3-where-an-id-filter-fails) must independently preserve the readable state.

### 8.2 Write, read and retire

1. **Reserve before redo.** The recovery process reserves space for the whole tree before a speculative commit can change visibility.
   For `COMMIT PREPARED`, use the original prepared XID. `PREPARE` and abort do not create committed entries.
   Keep unsupported two-phase or destructive effects behind the replay gate.
2. **Publish a consistent cut.** Coordinate removal from recovery's running set, publication of the list entry and completion of redo.
   A reader must see either the earlier running state or the completed decision with its entry.
   If a record is in progress, retry snapshot capture at a completed boundary. Do not hold a snapshot lock across network waits or redo I/O.
3. **Capture once.** Obtain `S` using [section 7](#7-build-the-snapshot-once). Check the generation and `F <= S <= P`.
   If `P < S`, wait for replay. If `S < F`, obtain a new authorized horizon. Never substitute F without authorization.
   Scan backward from the tail. Stop at the first `end_lsn <= S`. Copy later trees into the snapshot's exclusion set.
   Merge with running XIDs, adjust `xmin` and register the protected snapshot before releasing the capture guard.
4. **Read locally.** Keep the exclusions fixed for the snapshot lifetime. Newer leader replies cannot change this snapshot.
   PostgreSQL [copies recovery `subxip` even on overflow](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L638-L652).
   Preserve the same exclusions in snapshot copies and parallel workers. Disable reuse across incompatible horizons.
5. **Retire from the head.** Advance F only through locally replayed, certified and completely published history.
   Require a matching leader publication notice, not just a local flush or apply report.
   Under the capture guard, advance F and remove all entries with `end_lsn <= F`.
   Late replies below F must retry. Existing readers retain their private copies and physical protection.
   Freeing a queue entry does not authorize removal of an old tuple version.

**Worked example.** Assume one history, `F = 100`, `P = 140`, and no other running XIDs.

```text
head                                                    tail
end LSN     110          120          130          140
top XID      85           83           86           80
children      -         87,88           -            -
```

| Event | Shared list by end LSN | Extra XIDs hidden by that reader |
| --- | --- | --- |
| Reader A captures `S = 100` | 110, 120, 130, 140 | 85, 83, 87, 88, 86, 80 |
| Publication advances F to 120 | 130, 140 | A still hides all six XIDs |
| Reader B captures `S = 120` | 130, 140 | 86, 80 |
| A delayed response supplies `S = 110` | 130, 140 | Reject the response and request a new horizon |

### 8.3 Capacity and restart

Bound both shared bytes and the number of XIDs copied per snapshot. A single transaction can have many children.
PostgreSQL [allocates a finite recovery array](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2212-L2224)
using [the configured array limit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2075-L2083).
Check remaining space after native running XIDs. Never truncate the exclusion set or rely on `suboverflowed` to represent missing top-level XIDs.

- [The capacity policy](../decisions/speculative-list-capacity.md) selects a fixed list and retryable follower read errors for v1. Defer resizing until benchmarks.
- If the ring cannot fit a tree, close admission before unsafe redo. Keep durable replication independent.
  If retirement cannot help, drain protected views and invalidate coverage before private, committed-only replay.
  F is undefined while coverage is invalid. Reopen only from a verified readable base.
- If only the private snapshot cannot fit all exclusions, reject that request. Never serve a partial snapshot.
- After restart, disable follower reads until a trusted base and retained WAL establish complete coverage, or the whole local view becomes certified and published.
  If the local history lost the election, repair the files first. An empty replacement ring cannot undo speculative changes.

### 8.4 Linear search first, hash set only if measured

The shared queue answers a range question: **which commits follow S?** The snapshot answers a membership question: **is XID x excluded?**
Hashing the shared queue by XID would not help select or retire a WAL range.

| Operation | Baseline | Optional optimization |
| --- | --- | --- |
| Capture a snapshot | Copy each selected XID once. | Building a hash set still requires reading those XIDs. |
| Check an in-range XID | Use the native linear search over the combined recovery array. | Build an immutable snapshot-local XID hash set for expected constant-time membership. |
| Retire commits | Advance the ring head in WAL order. | No hash table needed. |

The optional set must cover the same membership test as the array, including overflow and parent resolution.
Keep the native range shortcuts. A hash set requires a lookup-path change, allocation and construction on each eligible snapshot.
Do not consult a mutable shared hash table from tuple visibility checks.

**Sizing hypothesis, not a result.** At a steady replay rate, expected queue length is approximately commits per second times mean residence time in seconds.
At 10,000 commits/s and 2 ms residence, that gives 20 trees. At 100 ms it gives 1,000.
Residence includes delays in leader publication and notification. Without periodic notices, an idle reader workload can still fill the queue.

**Benchmark before choosing a threshold.** Vary hidden XIDs from 0 to 1, 4, 16, 64, 256 and 1,024 within capacity.
Vary ordinary running XIDs independently. Compare point reads, long scans, repeated XIDs, misses and child-heavy transactions.
Measure snapshot construction, membership CPU, memory per reader, tail latency, queue depth and replay stalls.
Verify identical results across both lookup paths, including after retirement. Add hashing only if end-to-end savings exceed its construction cost.

**Sources:** [ReadIndex and replay boundaries](#1-what-a-fresh-read-needs), [commit redo and native lookup](#7-build-the-snapshot-once), `snapmgr.c` and `procarray.c` above.
