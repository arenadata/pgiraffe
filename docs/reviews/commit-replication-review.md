# Challenge review: PostgreSQL commit replication

**Follow-up:** [Q17 recheck of CR1–CR8](commit-replication-recheck.md) revisits this review after the speculative list and leader publication rule.
The original schedules below remain as baseline controls.

**Verdict: Keep the fixed-term example and its necessary commitment check. The check alone cannot guarantee fresh reads or safe automatic failover.**

**A follower may show X first** once it verifies commitment on its own matching history. The primary might fail before it ever publishes X.
Under the proposed fresh-read rule, a subsequent new primary read must show unchanged X, wait or fail.
Quorum-before-visibility alone does not provide that freshness guarantee.

For normal transaction success, all three recommend verified commitment of the exact decision, local SQL completion under valid authority and any requested remote application wait.
Local completion is a PostgreSQL compatibility recommendation. Raft does not require a second vote on SQL publication.
If the product promises publication on two nodes, require a separate application acknowledgement from the second node.
That promise still does not make the third node current.

## 1. The question

The [commit proposal](../research/postgresql-internals/commit-replication.md#5-replicating-a-commit-with-raft) shows a leader returning success after a durable quorum and local publication.
The [research requirements](../architecture/replication-reliability.md#7-agreed-research-scope) prohibit visibility before quorum commitment and allow explicitly stale replica reads.
They do not require a majority of SQL readers to see a change simultaneously.

Here **publication** means that a new, otherwise eligible MVCC snapshot can observe a committed insert.
Assume one logged row, no later update or delete, no access restrictions and separate, sequential read requests.
A fixed snapshot acquired before the commit is not a fresh read.

## 2. A publication majority does not solve read routing

Assume three full voters, one current-term insert X, and valid evidence of commitment on B before B exposes X.
The following is a counterexample to two proposed implications, not a measured PostgreSQL incident.

```mermaid
sequenceDiagram
    participant A as Primary A
    participant B as Follower B
    participant C as Follower C
    participant U as Reader
    Note over A,B: Raft has committed X. A has not published it.
    B->>B: Publish X
    U->>B: New snapshot
    B-->>U: X present
    U->>A: Fresh read after B replied
    A-->>U: X absent if A skips its read barrier
    A->>A: Publish X
    Note over A,B: Two nodes have now published X
    Note over A,U: A replies to the writer before the next read
    U->>C: New snapshot
    C-->>U: X absent because replay lags
    C->>C: Publish X
```

The first miss violates a **fresh primary read** contract. The second is permitted only on a route that allows stale results.
A majority at response time does not repair an earlier read or guarantee a later read on an arbitrary third node.

**Order check.** A Python `itertools.permutations` check considered all 5,040 orders of seven distinct events after commitment:
`publishA`, `publishB`, `publishC`, `success`, `readB`, `readA`, `readC`. Each read is one instantaneous snapshot observation.
Require `publishA < success`, `publishB < readB < readA` and `success < readC`. A read sees X exactly when local publication precedes it.
With the additional requirement `publishB < success`, 112 orders remain.
Seven satisfy `readA < publishA` and 25 satisfy `readC < publishC`. One satisfies both.
The counts allow `readC` anywhere after success. Only the diagram requires it to follow `readA`.
The counts are not probabilities. This small ordering check does not model PostgreSQL locks, elections, message delays or a complete Raft protocol.

**Sources:** The [three-node proposal](../research/postgresql-internals/commit-replication.md#5-replicating-a-commit-with-raft), the [read contract](../architecture/replication-reliability.md#7-agreed-research-scope) and the event constraints above.

## 3. What an acknowledgement proves

| Evidence | What it establishes | What it cannot establish |
| --- | --- | --- |
| B reports a durable append | B holds the matching WAL through the reported position. | B knows that the entry is committed or has replayed it. |
| Raft commits X | The selected history must preserve X under the protocol's assumptions. | Any particular node has made the row visible. |
| B finishes applying X | B can expose X to eligible new snapshots if commitment was verified before replay. | A or C has published X, or an older snapshot can see it. |
| A returns success under a local-publication policy | The protected decision is committed and A has published it. | An arbitrary asynchronous replica will show it. |

PostgreSQL already distinguishes [waiting for remote flush from waiting for remote application](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L3155-L3166).
It [selects separate wait modes](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L1127-L1135) and [wakes the queues independently](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L556-L565).
The primary [still advertises the writer as active during the wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557).
On a hot standby, [commit redo records status and expires the known active XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6175-L6191).

**Conditional wait cycle:** A waits for B to apply X before A leaves `ProcArray`. B waits for A to leave `ProcArray` before applying X.
Neither can complete even with a healthy network. This is a risk of combining two rules, not a deadlock in stock PostgreSQL.
If a stronger remote-application option is offered, the protocol must let B learn commitment independently of A's SQL publication.

**Sources:** PostgreSQL 18.0 `config.sgml`, `syncrep.c` and `xact.c`, linked above.

## 4. Issue register

These are design review findings. **Blocker** means an implementation must rule out the schedule before claiming the associated guarantee.
**Conditional** means the result depends on an interface or consistency choice. The examples are not reproduced failures of a Raft-enabled PostgreSQL server.

### CR1. Blocker: a follower needs proof before redo

**Schedule:** B has X locally but has not learned that X belongs to the committed prefix. An archive or restart supplies the same bytes.
If B lets normal redo run, [commit replay expires the transaction](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6175-L6191).
That [updates the standby snapshot horizon](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L4472-L4490) **inside** redo.
Recovery [updates the completed replay pointer afterward](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1999-L2021).
Checking this pointer after application cannot prevent exposure.

**Required test:** Pause immediately after XID expiration. No uncertified decision may have reached that step.
Enforce the selected history and complete record boundary before redo from streaming, local files, archive and [final promotion replay](../research/postgresql-internals/speculative-pages.md#5-what-postgresql-promotion-does).
Unknown commitment means wait, not end of WAL. Permit durable receipt and acknowledgement independently of replay.

**Control:** In a fixed three-voter group, A and B durably storing the same current-term entry can already constitute a majority.
Withholding B's reply tests knowledge, not absence of a quorum. To test actual absence, prevent durable replication to both peers.
Also deliver a commit heartbeat for Y to a node with rejected X at the same LSN.
Check the matching prefix for that replica and generation, not `min(localFlush, leaderCommit)` alone.
The [etcd heartbeat path caps commitment by peer match](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L694-L708).

### CR2. Blocker for fresh reads: a later publication can hide an earlier gap

**Schedule:** A inserts two independent commit records, X then Y. Raft commits through Y. Pause X's backend before `ProcArrayEndTransaction`.
Let Y's backend finish. A fresh read obtains a target through Y.
Even if the maximum published LSN is Y, [X can remain in the snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2304-L2324) and [its insert stays hidden](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/heap/heapam_visibility.c#L1063-L1081).

**Required test:** Register outstanding decisions before the read barrier can pass them. Wait for every decision through the fixed target, not the greatest completed LSN.
At target Y, a successful fresh snapshot must cover both decisions. Repeat with X still open and **no X commit record**. Y must not wait for that open transaction.
Wait before [taking `ProcArrayLock` in shared mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2227-L2235).
Otherwise, the reader can block [the exclusive lock needed to clear a group of XIDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L846-L851) while waiting for that group.
Recheck authority, configuration and history at snapshot admission. Retry if the evidence no longer applies.

Obtain [request-specific authority and a read target](../research/existing-solutions/consensus-comparison.md#4-raft-mechanisms-to-reuse) before the [first snapshot and each Read Committed refresh](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L315-L344).
[Executor startup can be too late](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/tcop/pquery.c#L475-L518).
Reject a cached authority check on isolated A after B and C elect B. Preserve older fixed snapshots. Do not relabel an imported snapshot as fresh.

**Limit:** If the target predates X, the lower bound alone does not forbid seeing Y without X above that target.
Requiring every snapshot to describe one exact WAL prefix is stronger than preventing pre-quorum visibility.
The overlapping transactions alone do not prove a SQL serializability violation.

### CR3. Blocker: a synchronous wake-up is not a commit certificate

**Schedule:** Isolate A's WAL stream before X reaches B or C. Leave the backend waiting and clear `synchronous_standby_names` on reload.
PostgreSQL [wakes every wait mode](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L975-L984).
The [wake-all path bypasses the LSN check and marks the wait complete](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L917-L943).
This differs from [cancellation and termination](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L300-L325), but none is a Raft decision.

**Required test:** Repeat with reload, cancellation, disconnect, asynchronous commit settings, backend death and restart.
Require an independent decision check for both visibility and success. Fence a locally committed but unresolved instance.
Drop the reply after commitment and verify that X survives failover. A missing reply does not prove rollback.
For extended query protocol, distinguish [statement completion during Execute](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/tcop/postgres.c#L2284-L2327) from [implicit transaction completion at Sync](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/tcop/postgres.c#L4960-L4972).

### CR4. Blocker for failover: how does B certify an inherited suffix?

1. A and B durably store current-term X after P. A commits, publishes and replies to the client.
2. A fails before telling B that X committed. B knows commitment only through P. C ends at P.
3. B wins the next election. X is present but belongs to an earlier term.

If B can only create its current-term marker **after** replay and the timeline fork, the proposed ordering can stall:

```mermaid
flowchart LR
    R["Replay X"] -->|requires| Q["Proof covering X"]
    Q -->|if only available via| M["Committed current-term marker"]
    M -->|if written only after| F["Timeline fork"]
    F -->|requires| R
```

The [promotion proposal](../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin) needs an explicit way out.
Forking at P can discard acknowledged X. Replicating old-term X to C and counting copies alone breaks the [current-term rule](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L259-L276).
This is a conditional progress failure, not a proof that native WAL cannot work.

**Required test:** Let B and C communicate, keep A and the archive unavailable, and send no new user writes.
Require automatic promotion with X intact. Crash B between certification and replay. Repeat without A's reply and across repeated elections at one WAL position.
Evaluate a durable pre-replay consensus entry bound to the elected tip, or prove another pre-fork certification path.
Such an entry must participate in elections and survive restart. A local term increment is insufficient.

### CR5. Blocker for two-phase commit: an unconfirmed abort can remove a prepare

**Schedule:** Commit `PREPARE TRANSACTION G` by quorum. On A alone, log `ROLLBACK PREPARED G`.
PostgreSQL [sets abort status before the replication wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2440-L2457).
If that status survives and recovery reuses it, [the stale-state check removes prepared state for either final outcome](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2193-L2211).
A heap visibility test alone misses the loss of the coordinator's right to commit G.

**Required test:** Guard prepare, commit prepared and rollback prepared at their own positions.
Test listing separately from resolution: [marking a prepare valid precedes the wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L1230-L1254), while [a concurrent resolver can still find it busy](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L570-L581).
Restore G and its locks on the selected history until an accepted decision resolves it. Never resurrect G after confirmed resolution.
This rejects replay-only repair of contaminated files, not [the rejoin policy](../decisions/former-primary-rejoin.md).

### CR6. Conditional: other SQL interfaces can disclose local state

- **Logical decoding:** With a pre-existing slot and no required standby-slot confirmation, a second authorized session can call `pg_logical_slot_peek_changes`.
  The SQL decoder [takes the primary's local flush position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/logical/logicalfuncs.c#L192-L198), [checks configured standby confirmation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/logical/logicalfuncs.c#L228-L237) and [decodes before checking the caller's limit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/logical/logicalfuncs.c#L251-L270).
  Test for an externally visible commit while ordinary reads still miss X. Bound authoritative output and slot advancement or reject unsupported use.
- **Commit metadata:** With timestamp tracking enabled, [the commit path records the timestamp](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1465-L1470) in [shared state](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/commit_ts.c#L205-L214).
  [`pg_last_committed_xact()`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/commit_ts.c#L419-L445) [reads that cache](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/commit_ts.c#L360-L378). Decide whether this reports local diagnostics or authoritative outcomes.
- **Sequences:** [Sequence changes are immediately visible and survive SQL rollback](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/mvcc.sgml#L295-L301).
  A transaction commit check cannot cover every SQL-visible effect while preserving that behavior. Define the protected scope explicitly.

### CR7. Blocker during membership changes: count the correct voters

**Schedule:** Change ABC to BCD. If nodes switch independently, AB can use the old configuration while CD uses the new one.
These two majorities have no common voter. Test elections, commitment and read confirmation during the transition.

**Cross-review correction:** ACD is **not** an unsafe joint vote here. AC and CD satisfy both majorities.
In fact, every three of ABCD suffice, but BC alone also satisfies both majorities. Requiring three would sometimes stall progress.
For a counterexample in the other direction, change ABC to CDE. ABD is a majority of the union but includes only D from CDE.
In joint mode, test both majorities separately. The [choice of membership protocol](../architecture/replication-reliability.md#7-agreed-research-scope) remains open.

### CR8. Blocker before reuse: replay limits cannot remove rejected physical state

**Schedule:** A writes a changed page to disk before quorum. B and C select another history. A restarts with a correct replay limit but the wrong page.
The limit prevents future redo. It does not undo [earlier page writes](../research/postgresql-internals/speculative-pages.md#4-what-survives-a-partition) or the status changes in CR5.

**Required test:** Fence A before startup can trust the old files. Verify the base, accepted history, prepared state and voter identity.
Follow [the rejoin policy](../decisions/former-primary-rejoin.md) for repair. Interrupt repair, restart and deliver delayed acknowledgements from before repair.
Require new evidence of the repaired node's matching prefix before counting it. Never copy a donor's vote or identity into service.

## 5. What to verify next

1. **Model CR4, CR7 and CR8 together.** Lose the commit notice, change leaders with no client traffic and interrupt recovery.
   Check preservation of acknowledged decisions separately from progress with a stable surviving majority.
2. **Model CR1–CR3 with separate publication events.** Permit either node to publish first. Pause one publisher and check fresh and stale routes independently.
   Compare ordinary success with an explicit remote-application wait. If replay stalls, the stronger wait may stall without preventing durable commitment.
3. **Define the protected interfaces for CR5–CR6.** The review recommends protection for final logical commit output and coordinator decisions.
   Whether commit metadata is authoritative remains open. Tentative output and nontransactional effects need explicit rules.

The [BiHA vendor documentation](../research/existing-solutions/biha.md#3-three-different-thresholds) distinguishes election and replication thresholds.
The [Neon source study](../research/existing-solutions/neon.md#2-sql-and-page-server-progress) separates durable WAL from downstream progress.
The [PolarDB source study](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes) examines SQL and page-write barriers separately.
None of these comparisons establishes a fresh-read guarantee for the proposed PostgreSQL design.

This review inspected source and [enumerated seven events](#2-a-publication-majority-does-not-solve-read-routing) for one committed insert on A, B and C.
The check varied publication, success and snapshot order. It did not run a cluster or verify a TLA+ model.
