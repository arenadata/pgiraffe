# Open questions: publication order, DDL and promotion

**Working direction.** Keep commit record end LSNs for ordering decisions on one verified history.
Use [Q18](#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps) to decide which decisions a reader can see.
[Q19](#q19-how-should-a-follower-resolve-a-read-waiting-for-its-own-lock) covers a separate standby lock conflict.
[Q20](#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal) covers the transition from election to SQL service.
All three questions remain open. The [v1 capacity policy](../decisions/speculative-list-capacity.md) applies only to the Q17 candidate.

## Q18. Can a fresh read avoid waiting for publication gaps?

**Yes, PostgreSQL can publish independent transactions out of WAL order.** This is a possible schedule on the default commit path.
It is not a reversal of WAL records. Publication here means visibility of an ordinary committed insert to a new eligible MVCC snapshot.

| Step | Backend X | Backend Y | New snapshot on the primary |
| --- | --- | --- | --- |
| 1 | Insert key 1. Commit record ends at 100. Flush and set local status. Pause before leaving `ProcArray`. | | Neither key |
| 2 | Still listed as running. | Insert unrelated key 2. Commit record ends at 150. Finish publication and reply. | Key 2 only |
| 3 | Finish publication and reply. | | Both keys |

These are illustrative positions. PostgreSQL [flushes the commit and sets transaction status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1498-L1509).
The backend [calls `ProcArrayEndTransaction` later](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2359-L2389).
It [clears its own XID or joins group clearing](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L666-L691).
The [snapshot lock preserves dependencies](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/README#L227-L257).
It does not require independent backends to leave in commit LSN order. Scheduling alone can create the gap.
This is a source inference. The [stock PostgreSQL experiment](../reviews/commit-replication-recheck.md#publication-logical-output-and-a-dependent-write) forced the delay with different synchronous settings.
It did not measure how often this occurs with default settings.

**What a monotonic LSN gives us.** At step 2, the greatest published commit end is 150.
The complete published prefix still ends before 100. No scalar cutoff in WAL order includes Y while excluding X.
The [standby CSN patch](read-index-mvcc.md#6-does-readindex-need-the-csn-patch) maps individual XIDs to commit LSNs. It does not impose that order on primary publication.

**How to detect a gap.** As a candidate, classify all decisions through a fixed target in WAL order.
Associate each decision with its XID tree and publication completion. A later completion with an earlier pending decision identifies a gap.
Advance the complete prefix only past consecutive resolved decisions. An open transaction without a decision is not a gap.
Registration must cover [the interval before the WAL insertion call returns](../reviews/commit-replication-recheck.md#q17-h-publication-tracking-can-start-too-late).
Do not infer completion from maximum LSN, `pg_xact` alone or a sample taken after the fact.

**Read rule to investigate.** Do not wait for every running writer. An overlapping write can be omitted if the resulting view preserves the promised order.
A missing client reply does not establish that nobody observed the write. A completed Y must not disappear from a subsequent fresh read.
Compare:

1. **Complete prefix, Q17 baseline.** Fix `R` once, confirm authority, then wait for publication gaps through R. Ignore later decisions.
2. **Ordered publication.** Delay Y's publication and successful reply behind X. Measure the effect of one stalled backend on unrelated writes.
3. **Leader snapshot with exceptions.** Return a coherent `(history, R, unpublished XID trees through R)` for that read.
   At step 2, return `(history, 150, {X})`. B also hides its own replayed decisions above 150.
   This is a different SQL contract from the exact-prefix baseline. A quorum-confirmed `ReadIndex` by itself does not contain these exceptions.

**Acceptance test:** Pause X, complete Y, read on B, then issue a dependent write on A. Repeat with X published before the read starts.
Test a delayed exception reply after ring retirement, an empty decision set, a child XID, a cached snapshot and a leader change.
Prove a consistent cut across authority, XID bounds, decisions and physical versions. An exception through R can need versions older than the ring floor.
If those versions are unavailable, retry rather than reconstructing the view from a scalar. Keep the exception protocol open until proven.

## Q19. How should a follower resolve a read waiting for its own lock?

**Keep WAL streaming independent of transaction completion.** The primary [sends through its flush position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3189-L3200).
[Heap WAL can be flushed while the transaction is open](../research/postgresql-internals/wal-emission.md). A follower replays physical records, not the original SQL.

The lock cycle uses **two transactions**. It remains possible even if all DDL WAL arrives after commit:

1. A Read Committed transaction on B reads table T and retains its local `AccessShareLock`.
2. A different transaction on A completes and publishes `ALTER TABLE T ADD COLUMN ...`. A does not require B's application for success in this example.
3. B receives the WAL. Redo needs `AccessExclusiveLock` on T. The reader blocks it.
4. The same reader starts its next statement after the DDL succeeded. A fresh barrier covers the DDL.
   If the reader waits indefinitely for replay, it waits for its own lock to be released.

An overlapping write outside the target is different. Returning the previous view here would break the fresh-statement promise.
The [three stages before the hypothetical barrier were reproduced](../reviews/commit-replication-recheck.md#a-reader-can-block-the-replay-it-needs).

**Investigation:** Can native standby conflict cancellation release the blocking lock within a bound when the reader waits on a latch?
Test finite and unlimited standby delay, savepoints and a retained cursor. Verify actual lock release, replay progress and client error behavior.
Use a completed first transaction as the control. A fixed Repeatable Read snapshot must remain fixed or fail.

## Q20. Can a new leader certify the inherited suffix using only native WAL?

**Agreed intermediate decisions:** Separate election from SQL readiness. Preserve the elected matching history and synchronize lagging voters.
Use a current-term `TERM_START` entry as the candidate Raft no-op. The inherited suffix and marker may share a transport batch once both exist.
They remain distinct entries. Do not equate election, local SQL status, list membership or new copies of an old-term entry with proof of commitment.

**Example.** In fixed ABC, A and B durably store matching X in A's term 7. That is already a majority.
B can lack proof after A fails. If B wins term 8, send missing X to C and append marker M in term 8.
Once B and C durably match through M under the applicable configuration, B can establish commitment through both X and M.
If X was already committed, the marker establishes knowledge; it does not commit X a second time.
Use the [five-voter control](../reviews/commit-replication-recheck.md#q17-f-promotion-needs-a-first-publisher) where the survivors cannot distinguish two original outcomes.

**Candidate to investigate, not an approved promotion sequence:**

1. Enter `LEADER_RECOVERING` after election. Close SQL admission and external outputs. Drain or cancel protected readers and invalidate old responses.
2. Verify the selected history, local files, durable voting state and active configuration. Catch peers up from their matching prefixes.
3. Determine whether B can finish private recovery through the selected tip and fork a timeline **before** it has commitment proof for every inherited record.
   This is stronger than [the capacity policy](../decisions/speculative-list-capacity.md), which permits a capacity bypass only for certified replay.
4. If safe, generate M, replicate the matching prefix through M and obtain a durable current-term quorum.
   Account for every WAL record PostgreSQL generates during promotion. Do not treat a timeline change itself as consensus.
5. Confirm current authority, complete local publication and establish SQL readiness. Only then enter `LEADER_READY` and serve clients.

**Open question:** Can PostgreSQL perform step 3 without irreversible external effects, a conflicting branch or a second consensus log?
If not, compare a durable pre-fork certification entry bound to the exact elected tip with the [position-log fallback](raft-state-mapping.md#6-what-is-still-open).
Do not assume an elected node can issue its own publication notice before recovery completes.

**Acceptance test:** Keep the former leader and archive unavailable. Require progress with a stable surviving majority and no client writes.
Test already replayed X, blocked DDL, an oversized tree, a second election at the same end and a crash at each transition.
Verify that an isolated or superseded winner never opens service. Preserve acknowledged X and voting evidence across repair.
Measure time to first safe write separately from time to restore redundancy.

**Sources:** [Raft §§5.3–5.4](https://raft.github.io/raft.pdf#page=8), [native promotion sequence](../research/postgresql-internals/speculative-pages.md#5-what-postgresql-promotion-does),
[original CR4](../reviews/commit-replication-review.md#cr4-blocker-for-failover-how-does-b-certify-an-inherited-suffix), [Q17 follow-up](../reviews/commit-replication-recheck.md#q17-f-promotion-needs-a-first-publisher).
