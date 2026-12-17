# Pipelined writes and a dependent client request

**Finding:** Raft permits overlapping replication. Delayed acknowledgements alone do not cause PostgreSQL physical replicas to evaluate the same SQL differently.
There is a related risk if a follower publishes a transaction before the leader and the client then changes nodes.
These are reasoning examples, not cluster tests.

## What Raft permits

The [extended paper, §9.3, page 15](https://raft.github.io/raft.pdf#page=15) explicitly allows batching and pipelining.
[Ongaro's dissertation, §10.2.2, page 142](https://web.stanford.edu/~ouster/cgi-bin/papers/OngaroPhD.pdf#page=160) gives the exact schedule:
the leader can transmit the next entry while the follower writes the previous entry to disk.

[Figure 2](https://raft.github.io/raft.pdf#page=4) and [§5.3](https://raft.github.io/raft.pdf#page=6) distinguish appending entries from applying committed commands.
The leader can send Y before it knows X reached quorum. The follower must match the preceding log entry.
If Y arrives first and its predecessor is missing, the follower rejects that append. It does not execute Y against a gap.
For a fixed three-voter group, suppose A and B durably match through current-term Y.
Once A verifies B's success through Y, it can commit the prefix including X even if X's separate reply is missing.
A late success for X must not lower B's confirmed match position. Canonical application proceeds in log order after commitment.

## Why the proposed divergence does not occur

Assume A inserts a new row X with key 7. B privately replays X. B's reply is delayed.
Another session on A runs `UPDATE accounts SET balance = balance + 1 WHERE id = 7` before A publishes X.
Assume no other row with key 7 exists.

- If the caller waits for successful `COMMIT` on A, the proposed publication rule already makes X visible to a new snapshot on A.
- If both statements belong to one transaction, the writer sees its own insert. The first statement is not a separately committed transaction.
- A concurrent Read Committed command can miss that unpublished insert and return `UPDATE 0`.
  An update of an existing row already being changed can instead wait and recheck the predicate.
  See [PostgreSQL 18 snapshot rules](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/mvcc.sgml#L317-L351).

In the zero-row case A emits no heap update for key 7. B never receives an instruction to evaluate `WHERE id = 7`.
For an actual update, redo [reads the logged block and tuple location](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L716-L725),
[updates the specified old tuple](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L756-L781)
and [installs the new version](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_xlog.c#L901-L919).
Under the [physical WAL design](raft-state-mapping.md), B replays the change. It does not evaluate the SQL predicate again.

## Regression case: read on B, dependent write on A

1. A knows X is committed. Pause its backend before `ProcArrayEndTransaction()`. This is a publication delay, not a missing quorum proof.
2. B has proof and has published X. A fresh follower read returns key 7 to a client.
3. After that result, the client starts a new Read Committed `UPDATE` on A. No other transaction changes the row.
4. If A takes a snapshot while X is still hidden, the update can return zero rows. Both replicas eventually agree, but the client observed X disappear.

**Proposed requirement:** Gate the snapshot used to select write targets as well as read-only snapshots.
For a session guarantee, carry the verified history and minimum observed position from B to A.
For a global freshness guarantee, establish a fresh barrier without relying on the client to supply one.
Wait for complete local publication through the required prefix before taking the snapshot. Do not refresh an existing fixed snapshot silently.
If B exposes X before commitment, even this rule cannot guarantee that X will survive.

This schedule tests [CR2](../reviews/commit-replication-review.md#cr2-blocker-for-fresh-reads-a-later-publication-can-hide-an-earlier-gap)
and the [Q17 model](read-index-mvcc.md). Test delayed and reordered acknowledgements separately from delayed SQL publication.
