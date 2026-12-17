# Raft structures mapped to PostgreSQL physical WAL

**Working model:** use native WAL as `log[]`. One complete WAL record represents one logical entry.
Use its exclusive end LSN as the candidate index. Store term boundaries separately from ordinary record headers.
The [Q1–Q10 decisions](../open-questions.md) select this design for investigation. They do not prove that byte positions can replace sequential indexes.

```mermaid
flowchart LR
    H["Local durable state: identity, currentTerm, votedFor"] --> R["Raft engine"]
    W["Physical WAL: ordinary records and Raft markers"] --> T["Rebuilt map: entry position to term"]
    S["Snapshot anchor: position, term, membership"] --> T
    T --> R
    P["Per peer: next probe and durable match"] --> R
    R --> C["Known committed prefix"]
    C --> A["Primary: allow SQL publication"]
    C --> B["Standby: allow redo"]
```

Start with [the seven state fields](#1-state-from-figure-2), then [the log representation](#2-log-entries-and-terms) and [the RPC fields](#3-messages).
[Membership and snapshots](#4-membership-and-snapshots) preserve the meaning of the log after recycling.
The [worked example](#5-one-batch-three-entries) shows why a flushed byte, a matched entry and a visible transaction differ.
[Open questions](#6-what-is-still-open) identify the limits of the mapping.

Names such as `raft_commit_lsn` describe proposed logical values, not existing PostgreSQL fields or a fixed C layout.
The canonical reference is the [extended Raft paper, Figure 2](https://raft.github.io/raft.pdf#page=4).
See the [follower read study](follower-reads.md) for deployed read protocols. In [Q16](speculative-replay.md), speculative followers serve no SQL.

## 1. State from Figure 2

| Canonical field | PostgreSQL proposal | Owner and lifetime |
| --- | --- | --- |
| `currentTerm` | Highest election term this node has accepted. An election can advance it without producing WAL or a new timeline. | Every node, durable. Persist a higher term before replying. |
| `votedFor` | Stable candidate node ID or none for `currentTerm`. Persist a self-vote too. Never use a process ID, server address or timeline ID. | Every node, durable with the term. Never inherit the donor's vote. |
| `log[]` | Ordered complete physical WAL records plus their entry terms. Represent a compacted prefix by a durable snapshot anchor. | Every node. A counted append requires both the matching WAL and the metadata needed to interpret it to survive a crash. |
| `commitIndex` | `raft_commit_lsn`: end of the highest complete prefix this node knows Raft committed on the selected history. | Every node. Volatile in Figure 2. After restart, recover a trusted lower bound and re-establish missing proof before serving. |
| `lastApplied` | On a standby, completed redo through a verified entry plus the corresponding consensus effects. On a primary, track completion of covered decisions separately. | Every node. A single native LSN does not describe both paths. Recover progress from compatible files and verified history. |
| `nextIndex[peer]` | A probe cursor: identify the preceding entry, then send its successor. At the tip, wait for the next complete record. | Leader only. Reinitialize after election. A failed match moves the probe to an earlier record boundary. |
| `matchIndex[peer]` | Last complete matching entry proven durable on that peer. Count the leader's own durable prefix separately or as a local peer. | Leader only. Initially unknown for remote peers. Reject stale replies after replacement or repair. |

**Additional runtime state.** The paper's rules also need the local role, known leader, election and heartbeat timers and votes received this term.
Keep those in memory. Treat the eligible voter set as replicated state. A candidate is not yet a writable primary.
An elected leader still needs [safe promotion and current-term commitment](extension-feasibility.md#5-replay-promotion-and-rejoin).

**Storage candidates, not decisions.** Evaluate core-owned control fields or a durable node-local file for identity, term and vote.
Keep local promises independent of the WAL suffix that Raft can replace. Shared memory can cache progress and term ranges.
Catalogs can expose membership, but the Raft engine must determine membership without waiting for SQL replay.
The [persistence study](extension-feasibility.md#3-persistent-state-and-wal-recycling) explains the control-file size and recovery constraints.

**Why `lastApplied` needs special treatment.** PostgreSQL can [change pages before WAL insertion](../research/postgresql-internals/wal-emission.md).
The primary does not replay its own log to apply SQL. A new snapshot can still exclude an earlier transaction after a later one finishes.
For a fresh read, require [all covered decisions to finish](../reviews/commit-replication-review.md#cr2-blocker-for-fresh-reads-a-later-publication-can-hide-an-earlier-gap).
Do not wait for an open transaction that has no decision in the prefix.
On a standby, [check commitment before redo](../reviews/commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo). Observing replay afterward is too late.

**Sources:** [Raft Figure 2 and §5](https://raft.github.io/raft.pdf#page=4), [Q1–Q10](../open-questions.md), [commit review](../reviews/commit-replication-review.md).

## 2. Log entries and terms

| Canonical concept | Native-WAL representation |
| --- | --- |
| Entry command | The complete physical record, including its resource manager, operation, block references and data. SQL text is not replicated as the command. |
| Entry index | Candidate `EndRecPtr` after decoding the record. A transaction can span many entries, interleaved with other transactions. |
| Entry term | The term of the leader that originally appended this entry. Look it up in a map of term starts. Replication by a later leader does not change it. |
| Entry match | Candidate `(entry term, record end LSN)` within one group, subject to the prefix proof below. |
| Current-term no-op | Proposed `RM_RAFT_ID` term-start WAL record. The marker belongs to the new term. It changes no user rows. |
| Configuration command | Proposed `RM_RAFT_ID` membership record. Keep ordinary heap, index and transaction records under their existing resource managers. |

**Verified PostgreSQL 18.0 layout.** The [existing `XLogRecord` header](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogrecord.h#L41-L53) has no Raft term or index.
The [reader exposes both boundaries](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogreader.h#L199-L207):

```c
	XLogRecPtr	ReadRecPtr;		/* start of last record read */
	XLogRecPtr	EndRecPtr;		/* end+1 of last record read */
```

**Navigation.** `index + 1` means the next decoded record, not `LSN + 1`. `xl_prev` points to the previous record's **start**.
Decode that record to obtain its end. At the retained boundary use the snapshot anchor.
Account for [alignment, continuation pages and segment switches](extension-feasibility.md#2-extension-components).
The logical entry count is not the difference between two LSNs.

**Term lookup.** Seed the map with the last included entry's term and position. Scan retained WAL in order.
For each term-start record, remember its own end LSN as the first entry of that term.
For a known record end, use the latest boundary at or before it on this history.
An election with no appended entry changes `currentTerm` but creates no term range.
If startup must write recovery records before a marker, their ownership needs an explicit durable rule. Do not silently assign the preceding term.

**Matching obligation.** Two different records of equal aligned length can end at the same LSN.
Moreover, two branches can have different record counts at the same byte position. The candidate must preserve Raft's log matching and election ordering.
Prove one writer per term, no position reuse in that term, immutable matching prefixes and safe recovery of partial tails.
Neither a CRC nor a timeline ID proves those properties. A sequential index is the fallback, not a substitute for safe writer identity.

**Sources:** [Raft §5.3](https://raft.github.io/raft.pdf#page=6), PostgreSQL `xlogrecord.h` and `xlogreader.h` above, [Q7–Q10 and WAL parsing](extension-feasibility.md#2-extension-components).

## 3. Messages

These are logical fields. They need not all travel in one packet. No new PostgreSQL wire format has been selected.

| Paper RPC | Canonical fields | Proposed interpretation |
| --- | --- | --- |
| `RequestVote` | `term`, `candidateId` | Election term and stable candidate identity in this group. Check eligibility and the durable vote. |
| `RequestVote` | `lastLogTerm`, `lastLogIndex` | Term and end LSN of the candidate's last durable complete entry, or the snapshot anchor. Compare entry term first, then position for equal terms. Do not advertise only the committed tip. |
| Vote reply | `term`, `voteGranted` | Receiver's current term and vote result. Persist any new term or vote before responding. Count each eligible identity once. |
| `AppendEntries` | `term`, `leaderId` | Sending leader's current term and identity. Older entries retain their original terms. |
| `AppendEntries` | `prevLogIndex`, `prevLogTerm` | End LSN and term of the entry immediately preceding the batch. Verify this anchor before extending the history. |
| `AppendEntries` | `entries[]` | Ordered WAL bytes for complete logical records and the evidence needed to recover their terms. Network frames can split records. An empty list is a heartbeat. |
| `AppendEntries` | `leaderCommit` | Leader's known committed boundary. The receiver advances only through a locally verified matching prefix covered by the request. |
| Append reply | `term`, `success` | Receiver's current term and match result. Associate success with the exact request and durable end. An explicit matched end is a possible optimization, not a Figure 2 field. |

**What exists today.** PostgreSQL tracks [sent, written, flushed and applied locations](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/replication/walsender_private.h#L44-L57).
`sentPtr` is not `nextIndex`. `flush` alone is not `matchIndex`. `apply` is not `commitIndex`.
The sender needs peer identity, matching history and a complete durable entry before counting a reply.
Keep WAL transport running before commitment. Otherwise a leader can wait for acknowledgements of bytes it has not sent.

**Leader rule.** Advance to a later entry N by counting matching durable copies only when `termOf(N) == currentTerm`.
Require the applicable majority, or both majorities in joint mode. Committing N also commits its predecessors.
Never commit an older-term entry merely by counting new copies of it.

**Conflict handling.** A mismatch rejects the append. Probe backward to a common entry or transfer a snapshot.
Raft can replace an uncommitted suffix. PostgreSQL cannot undo divergent pages by deleting WAL.
[The rejoin policy](../decisions/former-primary-rejoin.md) requires fencing and offline rewind or rebuild for a divergent former primary.

**Sources:** [Raft Figure 2](https://raft.github.io/raft.pdf#page=4), [§5.4](https://raft.github.io/raft.pdf#page=8), `walsender_private.h` above and [transport requirements](../open-questions.md).

## 4. Membership and snapshots

Figure 2 omits membership and compaction. [Section 6 of the paper](https://raft.github.io/raft.pdf#page=11) uses special configuration entries.
Under that protocol, a server uses the latest configuration in its log even before that entry commits.
During joint consensus, require separate majorities of the old and new sets. Retain both sets in a snapshot taken in that phase.
The project's [choice of membership protocol](../research/existing-solutions/consensus-comparison.md#membership-and-joint-consensus) remains open.
Do not substitute the list of connected standbys for either voter set. A learner does not vote.

| `InstallSnapshot` or snapshot state | PostgreSQL proposal |
| --- | --- |
| `term`, `leaderId` | Authority for installation. The physical donor can differ from the leader under [the bootstrap proposal](../decisions/follower-bootstrap.md). |
| `lastIncludedIndex` | Committed entry K. In the native candidate its position is the complete WAL end W. Keep K and W distinct if the chosen log supports entries without WAL bytes. |
| `lastIncludedTerm` | Original term of K. It need not equal the leader's current term. |
| State machine and configuration | Trusted physical image, recovery WAL through W, selected history and membership at K. Never import the donor's node ID or vote. |
| `offset`, `data[]`, `done` | Chunk offset, bytes and transfer completion for one immutable generation. A multi-file transfer also needs file identity and verification. |
| Reply `term` | Receiver's current term. Distinguish chunk receipt, durable installation, catch-up and permission to serve. |

Retain a compatible suffix only if the anchor matches. Preserve WAL needed for PostgreSQL restart and recovery even if Raft could compact that prefix.
A checkpoint, backup endpoint and K serve different purposes. See [the recovery boundaries](../recovery/follower-bootstrap.md#4-what-the-backup-actually-covers).

**Sources:** [Raft Figures 11–13](https://raft.github.io/raft.pdf#page=12), [installation proposal](../experiments/reusable-snapshots.md#5-one-generation-several-installations), [persistent state](extension-feasibility.md#3-persistent-state-and-wal-recycling).

## 5. One batch, three entries

**Illustration, not a test result.** A leads B and C in term 7. All three are voters. The term marker precedes this batch.
Assume one history, matching predecessors and the [illustrative record lengths](../research/postgresql-internals/commit-replication.md#2-an-lsn-is-a-byte-position).

| Logical order | WAL command | Candidate index | Entry term |
| --- | --- | --- | --- |
| i | T1 inserts A | `0/1600068` | 7 |
| i + 1 | T2 inserts B | `0/16000B8` | 7 |
| i + 2 | T2 commits | `0/16000E0` | 7 |

1. A durably stores all three. B confirms through `0/16000B8`. C confirms only through `0/1600068`.
   A can advance `commitIndex` through the two inserts. Neither transaction has a committed SQL decision in that prefix.
2. B reports a byte flush at `0/16000D0`, inside the commit record. Its `matchIndex` remains `0/16000B8`.
3. B verifies and persists the whole record through `0/16000E0`. A and B now cover a current-term majority.
   A advances `raft_commit_lsn` to `0/16000E0`. T2 can complete local publication. T1 remains open.
4. B still needs commitment evidence before redo. C cannot apply T2 until it has both the missing bytes and matching proof.

**Sources:** [Commit replication example](../research/postgresql-internals/commit-replication.md#5-replicating-a-commit-with-raft) and [Raft Figure 2](https://raft.github.io/raft.pdf#page=4).

## 6. What is still open

- **Index and election proof.** Check whether variable-length WAL positions preserve matching and vote ordering under crashes, forks and recycling.
- **Promotion.** If the old leader dies before announcing commitment, the winner may have the bytes but lack proof.
  A marker available only after replay can [block promotion](../reviews/commit-replication-review.md#cr4-blocker-for-failover-how-does-b-certify-an-inherited-suffix).
  Two control entries at the same WAL end would require another ordering key.
  [Q20](publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal) records the intermediate decisions and the private recovery alternative.
- **Persistence and integration.** Select the durable storage, membership activation rule, restart proof and core interfaces. Preserve the existing WAL header layouts.
- **Alternatives.** Keep [a separate consensus log of WAL positions](../open-questions.md) as the comparison case.
  [BiHA](../research/existing-solutions/biha.md#3-three-different-thresholds) distinguishes elections from replication. [Neon](../research/existing-solutions/neon.md#3-election-and-fencing) illustrates term history.
  [PolarDB](../research/existing-solutions/polardb.md#1-from-wal-to-a-consensus-entry) illustrates the separate-position approach. None proves the native mapping.

**Sources:** [Extension feasibility](extension-feasibility.md), [commit review](../reviews/commit-replication-review.md) and [research scope](replication-reliability.md#7-agreed-research-scope).
