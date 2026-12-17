# Q16: Leader-only SQL with speculative physical replay

**Design proposal.** Keep native MVCC visibility checks. Let followers replay WAL before learning the consensus decision.
Only the authorized leader serves client SQL. It delays publication until a quorum confirms the change.

**Finding:** Native MVCC can delay ordinary heap visibility. It cannot determine which history won.
Reuse [the wait machinery](#2-what-postgresql-can-reuse), but keep [a distinct consensus decision](#3-can-the-existing-lsn-array-hold-the-decision).
That decision need not require a separate log or another disk write for every transaction.

```mermaid
sequenceDiagram
    participant U as Client
    participant A as Leader A
    participant B as Follower B
    participant C as Follower C
    U->>A: Write and commit X
    A->>A: Generate and flush WAL, keep X active
    A->>B: Matching WAL including X commit
    A->>C: Matching WAL including X commit
    B->>B: Flush and replay privately
    B-->>A: Durable matching end and completed replay
    Note over A,B: A and B suffice in this fixed three-voter example
    A->>A: Verify quorum and finish local publication
    A-->>U: Success
```

The [proposed order](#1-the-proposed-order) changes when followers apply data.
[Election examples](#4-what-an-election-can-and-cannot-decide) explain why recovery still needs proof.
[Read policy](#5-read-scaling-and-failure-tests) determines whether a follower can serve queries.

## 1. The proposed order

1. A client sends all reads and writes to the authorized leader A. The writer sees its own changes.
2. A modifies pages and produces WAL through the transaction decision. Keep the writer active for other snapshots.
3. A sends the WAL without waiting for commitment. Count A's own copy only after durable storage.
4. Followers persist matching WAL and run physical redo. A local commit can enter their transaction status before quorum.
   They report both durable and applied progress. No client can read that speculative state.
5. A validates the required quorum. It permits native transaction completion and publication.
6. A sends transaction success. A lost reply leaves the outcome unknown.

**Clarification:** A's local copy counts toward a durable majority, not as a follower apply acknowledgement.
With three voters the illustrated policy requires A plus one eligible follower. With five it requires A plus two.
Requiring all voters to replay is a different availability policy.

**Difference from Raft.** [Figure 2](https://raft.github.io/raft.pdf#page=4) applies committed entries only.
Here `physicalReplayEnd` can exceed `commitIndex`. Speculative redo must be private and repairable.
It is not canonical `lastApplied`. If the system cannot prevent externally visible effects, the candidate fails.
The [committed-only replay proposal](../reviews/commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo) remains the comparison case.

**Sources:** [Raft §§5.3–5.4](https://raft.github.io/raft.pdf#page=6), [state mapping](raft-state-mapping.md#1-state-from-figure-2).

## 2. What PostgreSQL can reuse

**Verified source:** PostgreSQL 18.0, `REL_18_0`. These are source findings, not measurements of a Raft implementation.

| Component | Existing behavior | Assessment |
| --- | --- | --- |
| `pg_xact`, `ProcArray`, MVCC snapshots | [During the synchronous wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557), local commit status can already be set while the XID remains active. [Removal happens later](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2384-L2389). | Keep native row visibility. Enforce the consensus decision before removal. No new tuple field follows from this requirement. |
| `SyncRepWaitForLSN()` | The backend [can skip the wait or choose a weaker mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L178-L187). It can [return on a configuration or LSN check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L207-L225). | Reuse the location of the wait and its queue design. A normal return is not a mandatory consensus check. |
| `WalSndCtl->SyncRepQueue[]`, `lsn[]` | [Queues and progress values](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/replication/walsender_private.h#L86-L96) track each wait mode. [Write, flush and apply advance independently](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L547-L565). | Reuse synchronization primitives. None of the three positions identifies a committed Raft prefix as defined today. |
| `WalRcv->flushedUpto`, `latestWalEnd` | The [former tracks local flush](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/replication/walreceiver.h#L91-L97). The [latter describes the sender's WAL end](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/replication/walreceiver.h#L113-L117). | Neither proves commitment. Do not overload either value. WAL must continue moving ahead of agreement. |
| WAL feedback | The receiver [syncs WAL, updates its position and wakes recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L993-L1026). It [sends write, flush and replay positions](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L1130-L1147). | Keep the three progress measurements. Bind accepted replies to a voter, generation, request, term and matching history. |
| `hot_standby=off` | This [startup setting controls queries during recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4973-L4986). | Useful for private replay, but it does not fence an old primary or validate promotion. Reassess [standby backup eligibility](../experiments/state-transfer.md#2-the-two-streams) if disabling hot standby. |

**Failure path.** A user cancellation [can end the wait after local commitment](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L300-L325).
Clearing standby names [wakes all modes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L973-L984).
A consensus wait must recheck the protected decision independently. If it cannot safely finish, fence the unresolved instance.
Retain separate checks for [prepared outcomes and logical decoding](../reviews/commit-replication-review.md#cr5-blocker-for-two-phase-commit-an-unconfirmed-abort-can-remove-a-prepare).
Disabling follower SQL does not protect an external consumer of a speculative backup or change stream.

**Sources:** PostgreSQL `xact.c`, `syncrep.c`, `walsender_private.h`, `walreceiver.h`, `walreceiver.c`, `config.sgml` above and [transaction boundaries](extension-feasibility.md#4-transaction-and-read-boundaries).

## 3. Can the existing LSN array hold the decision?

**Not with its current semantics.** In quorum mode PostgreSQL [sorts separate arrays of reported positions](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L712-L727):

```c
	*writePtr = write_array[nth - 1];
	*flushPtr = flush_array[nth - 1];
	*applyPtr = apply_array[nth - 1];
```

These are order statistics from eligible senders. They are not a vote on the identity of an entry.
Verify current-term commitment, the leader's own persistence, complete record boundaries and the active voter sets.
For an apply-qualified reply, require both durable match and replay coverage on that same eligible peer.

**Counterexample to using MVCC as the index.** T1 inserts a row but stays open. T2 inserts and commits.
Raft can commit the WAL covering both inserts and T2's decision. A new snapshot sees T2 but not T1.
Term-start and membership records can also advance commitment without publishing any SQL transaction.
In the reverse direction, a speculative follower can show local commit status for a decision that never reached quorum.
The [WAL prefix and transaction outcomes](../research/postgresql-internals/commit-replication.md#3-one-wal-prefix-two-transaction-outcomes) therefore answer different questions.

**Minimum representation to evaluate.** Let one Raft component own the logical committed prefix and wake waiters through that boundary.
If it already maintains `commitIndex`, expose its verified WAL mapping instead of storing a second independently updated `raft_commit_lsn`.
If no such state exists, a dedicated in-memory wait mode is one candidate. A new array cell would still represent new logical state.
Recomputing from currently connected peers alone is insufficient. A disconnect cannot revoke a previously committed prefix.
On restart recover a trusted floor and re-establish proof before exposing state.

**Network cost.** With private replay, the first report covering both persistence and application can satisfy the proposed writer wait.
There is no need to tell B that X committed *before* speculative redo. This does not eliminate election, read or recovery evidence.
With committed-only replay, A can reply after durable agreement and local publication without waiting for remote application.
Send the commit boundary on subsequent replication traffic or an idle heartbeat.
Only a stronger remote-application promise also needs confirmation after B learns the decision and applies it.
Waiting for speculative application can cost more than waiting for flush even with the same number of messages.

**Sources:** `syncrep.c` above, [Raft Figure 2](https://raft.github.io/raft.pdf#page=4), [replication messages](raft-state-mapping.md#3-messages) and [acknowledgement ordering](../reviews/commit-replication-review.md#3-what-an-acknowledgement-proves).

## 4. What an election can and cannot decide

**Reasoning examples, not cluster tests.** Assume crash failures, a fixed configuration, matching complete records and durable election metadata.

| Schedule | Consequence |
| --- | --- |
| Three voters. A and B persist current-term X. A dies before B's apply reply. | X already has a durable majority. An application wait can delay client success, but does not postpone the Raft decision. The next leader must preserve X. |
| Five voters. Only A and B have X. B replays it. C, D and E elect C and select a conflicting suffix. | No client saw B's state if isolation held. Both A and B can have rejected pages. Neither may serve or donate those files until repaired. |
| Same two copies, but B wins votes from C and D with a sufficiently up-to-date log. | B can retain X and later commit it through a current-term entry. Lack of a previous majority does not force rejection. |
| A replied, then failed before sending its commit notice. A survivor has X but lacks proof. | Electing a node with X preserves the bytes. It does not by itself establish the known committed boundary or SQL readiness. |

The [election restriction](https://raft.github.io/raft.pdf#page=8) preserves committed entries. It does not roll database files back.
Counting copies of an inherited older-term entry is insufficient. A new leader needs [a safe certification path](../reviews/commit-replication-review.md#cr4-blocker-for-failover-how-does-b-certify-an-inherited-suffix).
Private replay may allow more recovery work before certification. It still cannot authorize clients or erase contamination from an abandoned history.

**Policy gap.** [The rejoin policy](../decisions/former-primary-rejoin.md) covers a divergent former primary.
This candidate also needs a rule for every follower that physically applied a rejected suffix.
Quarantine such a copy before startup can trust its files. Preserve its durable vote and history evidence.
Prove safe rewind or rebuild from a trusted generation. Do not count unverified files toward availability.
This extension is proposed, not accepted.

**Sources:** [Raft §5.4](https://raft.github.io/raft.pdf#page=8), [physical persistence](../research/postgresql-internals/speculative-pages.md#4-what-survives-a-partition), [the rejoin policy](../decisions/former-primary-rejoin.md).

## 5. Read scaling and failure tests

| Candidate | Follower state | Reader policy | Main cost |
| --- | --- | --- | --- |
| Leader-only speculative replay | May contain rejected changes | Authorized leader only, including after failover | More nodes may need repair. The leader runs all SQL. |
| Committed-only replay | Trusted base plus verified committed records | Stale reads by explicit agreement; fresh reads after a barrier | Commit evidence before redo and possible replay waits. |
| Mixed roles, for study | Private speculative voters plus committed-only readers | Readers use a separate protected installation | Extra WAL traffic, storage and operational roles. |

**ReadIndex is insufficient on a speculative copy.** It proves a minimum. An ordinary SQL snapshot can include later rejected effects.
See the [read-routing counterexample](follower-reads.md#5-which-read-contract-fits-postgresql).
[Q17](read-index-mvcc.md) evaluates a protected readable view on the same follower.
Leader-only service also needs a current authority check. Routing clients to a server that merely believes it is leader is insufficient.

**Proposed validation.** Model three and five voters with separate durable, physically replayed, committed and SQL-visible positions.
Crash after each step in section 1. Test cancellation, configuration reload, promotion, backups, rejected prepared decisions and a missing archive.
Measure time to first safe write and time to restore redundancy separately. Compare the number of copies requiring repair.
Do not treat an unanswered commit as an abort or allow an isolated old leader to serve fresh reads.

**Comparison:** [BiHA](../research/existing-solutions/biha.md#3-three-different-thresholds) distinguishes replication and election requirements.
[Neon](../research/existing-solutions/neon.md#2-sql-and-page-server-progress) separates WAL durability from compute progress.
[PolarDB](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes) investigates the opposite trade-off: restricting physical effects before agreement.
None proves that private speculative replay is safe in upstream PostgreSQL.

**Sources:** [Follower-read study](follower-reads.md), [research scope](replication-reliability.md#7-agreed-research-scope) and comparison studies above.
