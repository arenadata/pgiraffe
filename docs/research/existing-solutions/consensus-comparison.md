# Consensus and physical PostgreSQL replication

## 1. Findings

**Keep Raft as the first candidate for physical WAL consensus.** The deciding test is whether PostgreSQL can recover the agreed history after a leader change.
An election alone cannot establish that property.

| Question | Finding |
| --- | --- |
| Can existing PostgreSQL provide the baseline? | [Synchronous replication and failover managers](#2-postgresql-baseline) cover different parts of the problem. |
| Is waiting before replying to `COMMIT` sufficient? | [No.](#3-where-visibility-can-escape) Cancellation, replay and restart need independent checks. |
| Can existing Raft code guide the design? | [Read authority and membership](#4-raft-mechanisms-to-reuse) have concrete precedents. Neither defines a PostgreSQL snapshot. |
| Which implementation is closest? | [Compare nine PostgreSQL designs](#5-physical-wal-precedents). [dirac/pg-raft](dirac-pg-raft.md) replicates physical WAL operations through Raft and certifies inherited history before promotion. |
| What transfers from other databases? | [Shard-based Raft systems](#6-raft-in-deployed-databases) distinguish log commitment, application and SQL visibility. |
| Why start with Raft? | [Leader selection](#7-protocol-comparison) fits ordered WAL. Keep a second design for [comparison in phase 2](../../open-questions.md). |

This study compares designs against the [agreed research scope](../../architecture/replication-reliability.md#7-agreed-research-scope).
The upstream baseline is PostgreSQL 18.0. The individual studies identify the separate product revisions and documentation limits.
Use the [nine project dossiers](postgresql/README.md) to compare client behavior, administration and recovery plans.
The [six questions](postgresql/analysis-questions.md) distinguish the replication transport from the contents of the consensus log.
This comparison does not rank measured throughput or failover time.

## 2. PostgreSQL baseline

Consider three nodes A, B and C in separate zones. A is the primary. All three start on the same history.
Use durable storage, logged tables, `fsync=on` and these settings for the fixed baseline:

```conf
synchronous_standby_names = 'ANY 1 (b, c)'
synchronous_commit = on
```

In the ordinary success path, A flushes locally and waits for B or C to flush.
Suppose B confirms transaction X and C lacks X. A then fails.
Promoting C alone loses X. B and C must establish which history contains X before promotion.
Comparing log sequence numbers (LSNs) alone works only on a common history.
`remote_apply` waits for replay on the selected standby. It does not choose the next primary.

| Existing approach | What it adds | Limit for this study |
| --- | --- | --- |
| [PostgreSQL `ANY 1`](postgresql-synchronous-replication.md) | A second durable copy on the normal commit path | No election or fencing. A and B can satisfy the wait even if a different manager has authorized C. |
| [Patroni quorum mode, strict mode and fencing](patroni.md) | Coordinates eligible voters, checks WAL positions and uses an external leadership lock | Requires a distributed configuration store. Strict mode does not close the [cancellation path](#3-where-visibility-can-escape). |
| [`pg_auto_failover`](pg-auto-failover.md) | A monitor coordinates state transitions and health checks | With `number_sync_standbys=0`, the monitor can clear the standby list to continue writes. The `wait_primary` fallback disables failover but conflicts with the minority-write rule. |
| External timeline allocation | A coordinator reserves unique branch IDs and the proposed PostgreSQL interface avoids two archive reads | [The draft](../../architecture/replication-reliability.md#3-what-the-patch-changes) does not fence writers or establish WAL durability. |

Use the fixed configuration for performance comparisons and Patroni for managed failover comparisons.
Do not treat the fixed configuration as a complete high-availability system.
Record the actual synchronous set throughout each managed test.

**Sources:** PostgreSQL [synchronous replication](https://www.postgresql.org/docs/18/warm-standby.html), [commit settings](https://www.postgresql.org/docs/18/runtime-config-wal.html), [failover](https://www.postgresql.org/docs/18/warm-standby-failover.html); Patroni [quorum and strict modes](https://patroni.readthedocs.io/en/latest/replication_modes.html), [watchdog](https://patroni.readthedocs.io/en/latest/watchdog.html); `pg_auto_failover` [Synchronous vs. asynchronous replication](https://pg-auto-failover.readthedocs.io/en/main/architecture.html).

## 3. Where visibility can escape

**Primary.** For a normal synchronous commit, PostgreSQL [records local commit status before it waits](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1502-L1557).
The backend still holds locks and appears active during that wait. It [leaves the active set after the commit routine returns](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2365-L2389).
The following branches have different consequences:

| Event | PostgreSQL 18.0 behavior | Required test |
| --- | --- | --- |
| User cancels the replication wait | [Issues a warning and ends the wait without rolling back](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325). | Capture warnings and final protocol status. From another session, check whether X appears before quorum. |
| Administrator terminates the backend during the wait | [Suppresses further output and ends the wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L288-L309). | Check database visibility separately from client success. |
| Configuration removes all synchronous standbys | [Wakes queued waiters](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L966-L994). | Ensure an ordinary configuration reload cannot bypass the consensus rule. |
| Transaction uses two-phase commit | [Prepare](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L1230-L1254), [commit prepared](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2369-L2382) and [rollback prepared](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2451-L2457) have distinct waits. | Fail over at each step. Check that the prepared state and final decision agree across nodes. |

The [user cancellation warning (`syncrep.c:322`)](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L322-L322) says:

```c
errdetail("The transaction has already committed locally, but might not have been replicated to the standby.")));
```

**Standby.** Recovery [checks the WAL receiver's flush position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3906-L3909) and [replays WAL records](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1827-L1830).
Hot standby commit replay [updates transaction status and removes the transaction from the known active set](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6175-L6191).
These steps do not check a Raft commit index.
An explicitly stale read may omit recent committed transactions. It must not include a transaction from a discarded branch.

**Test design:** In a three-voter group, a current-term record durable on A and B already has a majority.
Delaying B's acknowledgement alone does not demonstrate a missing majority.
Instead, isolate A before X reaches either peer. Cancel the wait, query A from another session, then restart A in isolation.
Let B and C elect a leader. Check A again before and after repair.
For a standby test, distinguish receipt from evidence of commitment. Include a conflicting old-term suffix during a leader change.

**SQL boundary.** PostgreSQL makes `setval()` changes immediately visible and does not roll them back.
Unlogged tables do not replicate their contents. An unconditional promise about *every* SQL effect conflicts with existing PostgreSQL behavior.
The architecture must state which operations it protects, restricts or treats separately. Do not silently include these objects in a zero-loss claim.

**Sources:** PostgreSQL 18.0 code linked above, [sequence functions](https://www.postgresql.org/docs/18/functions-sequence.html), [CREATE TABLE: UNLOGGED](https://www.postgresql.org/docs/18/sql-createtable.html); [Raft specification, `AdvanceCommitIndex`](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L259-L276).

## 4. Raft mechanisms to reuse

**Reads.** In a multi-voter group, etcd's Raft implementation [defers read-index requests](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1357-L1362) until the leader commits an entry in its term.
In [`ReadOnlySafe` mode](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L2155-L2159), the leader records the committed index and contacts voters.
It [processes their acknowledgements](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1592-L1602) before it returns the safe index.
The application must [wait for local application through the safe index](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/node.go#L219-L224).

**PostgreSQL implication:** Before taking a new primary snapshot, verify leadership and make the required committed changes visible.
Do not replace an existing repeatable-read snapshot. A confirmed leader does not make every SQL isolation level serializable.
Do not use a demotion timeout as proof of read authority.

### Membership and joint consensus

Suppose database node D must replace voter C. First let D catch up as a non-voting learner.
Membership in ABC does not mean B has every committed entry. A and C can commit while B lags.

**Counterexample to an unsafe switch, not a valid Raft execution.** Even if all four logs start identical, a direct switch can fail:

1. All four nodes have the same log through index 100. A leads in term 7.
2. Imagine that an administrator changes the voter list locally on B and D to ABD without a consensus decision.
   A and C still use ABC. A network partition separates A and C from B and D.
3. A replicates X at index 101, term 7, to C. A counts A and C as a majority of ABC and reports success.
4. B starts an election in term 8. B and D still match through index 100. Neither knows about X.
   Under the unsafe local rule, B wins with votes from B and D. B replicates Y at index 101 to D and reports success.

The conflict concerns entries **after** the common prefix. Even one leader per term would not prevent it.
Raft's Leader Completeness property requires every later leader to contain X. The unsafe switch breaks that guarantee.
With ABC unchanged, B would need a vote from A or C. Both have a newer log and would reject B.

The etcd Raft library supports a temporary rule called **joint consensus**:

1. Before the change, two of A, B and C form a majority.
2. [Enter the joint configuration](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/confchange/confchange.go#L51-L78). Each [election](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/quorum/joint.go#L58-L75) and [log commitment](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/quorum/joint.go#L46-L56) requires a majority of **each** set. A and B count toward both.
3. [Leave the joint configuration](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/confchange/confchange.go#L94-L121). Only the new set ABD counts.

| Voters in agreement during step 2 | Old set ABC | New set ABD | Joint quorum |
| --- | --- | --- | --- |
| A, B | 2 | 2 | Yes |
| A, C | 2 | 1 | No |
| B, D | 1 | 2 | No |
| A, C, D | 2 | 2 | Yes |

The library also supports [one voter change at a time](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/confchange/confchange.go#L128-L145).
The etcd 3.6.0 server uses separate requests to [add a learner](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/server.go#L1385-L1396), [promote it](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/server.go#L1515-L1522) and [remove a member](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/server.go#L1438-L1443).
Promoting D first temporarily requires three of four votes. Removing C first temporarily requires both remaining voters.
Compare both approaches for PostgreSQL. Neither guarantees uninterrupted writes under every additional failure.

**Sources:** etcd Raft code linked above; [Raft, §§5.4 and 6, Figure 10](https://raft.github.io/raft.pdf); PostgreSQL [transaction isolation](https://www.postgresql.org/docs/18/transaction-iso.html).

## 5. Physical WAL precedents

**Recommendation for pgiraffe:** Put protocol decisions in a preloaded C worker. Enforce them in PostgreSQL at the [transaction, snapshot, recovery and promotion boundaries](../../architecture/extension-feasibility.md).
This choice keeps three full PostgreSQL nodes and requires no separate consensus service.
No examined design establishes all the required guarantees as an extension on stock PostgreSQL.

| Study | Where the mechanism runs | What to reuse | What it does not establish for pgiraffe |
| --- | --- | --- | --- |
| [PostgreSQL synchronous replication](postgresql-synchronous-replication.md) | Stock server | WAL streaming and distinct flush and apply reports | A reply count cannot select a safe successor. |
| [Patroni](patroni.md) | External daemon and distributed configuration store | Test quorum transitions and watchdog timing | A leader lock does not protect every SQL snapshot or commit path. |
| [pg_auto_failover](pg-auto-failover.md) | Separate monitor extension and external keepers | Distinguish candidate eligibility from catching up | The monitor is not a third durable WAL voter. |
| [Sawada's pg_raft](masahiko-sawada-pg-raft.md) | PostgreSQL extension | Worker messaging and election tests | An elected worker on a writable server cannot authorize recovery. |
| [pgElephant pgraft](pgelephant-pgraft.md) | PostgreSQL extension with embedded Go Raft | Persist before messaging. Distinguish queued from applied entries. | Its key/value log does not certify PostgreSQL commit records. |
| [dirac/pg-raft](dirac-pg-raft.md) | External Raft node with FUSE or a patched server and C extension | Commit an independent term entry before promotion. Compare early and late waits. | [Disk synchronization is optional](dirac-pg-raft.md#when-a-copy-counts). The four hooks do not cover every transaction setting or fresh read. |
| [BiHA](biha.md#deployment-and-adoption) | Extension and vendor server patches | Separate vote, write and replication thresholds | Vendor documentation does not locate the visibility checks. |
| [Neon](neon.md#8-extension-or-core) | Extension, server fork, safekeepers and page servers | Fence obsolete WAL writers and verify term history | Replacing compute does not repair local PostgreSQL files. |
| [PolarDB](polardb.md#deployment-and-transfer-to-pgiraffe) | Modified server with an X-Paxos child | Study the early synchronous wait and page-write checks | The synchronous path does not prove asynchronous or fresh-read safety. |

**Why this combination?** A worker can check a voting round without changing the WAL header.
Only the server controls when ordinary transactions leave the active array and when startup can fork a timeline.
An external manager can automate repair but cannot close these intervals. A built-in engine could enforce the same rules.
Prefer it if a small interface cannot keep recovery safe without exposing PostgreSQL internals.

**First comparison to run.** Model committed-only replay and fenced private recovery before selective follower replay.
The first simplifies visibility. The second may let an elected node generate its first marker without serving SQL.
Reject either design if it loses an acknowledged write or cannot recover with a stable majority and the archive offline.
If neither can certify the inherited history, test [pre-fork certification](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).
Keep [position consensus](#8-log-alternatives-and-failure-tests) as the alternative to native WAL entries.
Compare performance only after the same safety checks pass.

**Sources:** Individual studies above, [failure controls](../../reviews/commit-replication-recheck.md#1-disposition-of-cr1cr8) and [implementation choices](../../architecture/extension-feasibility.md#6-implementation-choice).

## 6. Raft in deployed databases

| System | Replication and visibility | Reads and recovery |
| --- | --- | --- |
| YugabyteDB | A tablet replicates a DocDB write batch. Distributed transactions can leave provisional records until transaction status resolves. | Strong reads use [leader authority and MVCC safe time](https://github.com/yugabyte/yugabyte-db/blob/0b991432600b7b451c8418286f83b50c3fb3af13/src/yb/tablet/tablet.cc#L5472-L5504). Bootstrap [removes overwritten pending entries and applies committed entries](https://github.com/yugabyte/yugabyte-db/blob/0b991432600b7b451c8418286f83b50c3fb3af13/src/yb/tablet/tablet_bootstrap.cc#L936-L944). |
| CockroachDB | A range replicates a [`RaftCommand`](https://github.com/cockroachdb/cockroach/blob/22cec2232cf3ab2a0e5f93cd35aa1217d62a4400/pkg/kv/kvserver/kvserverpb/proposer_kv.proto#L313-L315). An [internal acknowledgement](https://github.com/cockroachdb/cockroach/blob/22cec2232cf3ab2a0e5f93cd35aa1217d62a4400/pkg/kv/kvserver/replica_raft.go#L1116-L1124) can precede [application](https://github.com/cockroachdb/cockroach/blob/22cec2232cf3ab2a0e5f93cd35aa1217d62a4400/pkg/kv/kvserver/replica_raft.go#L1279-L1281). SQL visibility also depends on transaction records and write intents. | The leaseholder serves current reads. Closed timestamps bound stale reads. Replicas recover from retained entries or a range snapshot. |

**Inference:** Keep quorum commitment, local application and SQL visibility distinct.
A committed WAL record can describe a page change inside an unfinished SQL transaction.
Conversely, an SQL commit record on local disk need not belong to the agreed WAL history.
Neither database replicates a PostgreSQL data directory. Its shard recovery procedure cannot substitute for physical recovery.
Use [quorum-confirmed reads](#4-raft-mechanisms-to-reuse) as the initial comparison rather than assuming a lease is safe.

**Sources:** YugabyteDB [write path](https://docs.yugabyte.com/stable/architecture/docdb-replication/raft/), [transaction status](https://docs.yugabyte.com/stable/architecture/transactions/distributed-txns/); CockroachDB [replication layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), [transaction layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), [follower reads](https://docs.cockroachlabs.com/docs/stable/follower-reads).

## 7. Protocol comparison

Assume three voting replicas, crash failures and arbitrary message delays. Each protocol below needs two votes or acceptances for a new decision.
Only the pair can progress in a 2–1 split. Progress also requires stable communication and leadership.

| Protocol | How a replacement leader preserves prior decisions | Implication for PostgreSQL |
| --- | --- | --- |
| Raft | Voters compare the candidate's last term, then index. Every elected leader already contains all committed entries. | A continuous prefix fits sequential WAL replay. A majority for a current-term entry commits its prefix. Counting copies of an older entry alone is unsafe. |
| Multi-Paxos | A new leader collects promises and recovers the highest accepted ballot per unresolved slot. Stable leadership amortizes phase one. | Independent slots can leave holes. A no-op cannot recreate required WAL bytes. Define prefix dependencies before accepting later positions. |
| Viewstamped Replication Revisited | The next designated primary selects a log from a view-change quorum by last normal view, then operation number. It may need to fetch that log. | The published protocol can avoid synchronous disk writes. For a full power outage, specify durable quorum storage and restart rules. |

**Assessment:** Raft avoids reconstructing a chosen prefix slot by slot during election.
That makes it a good first model, not proof of superior latency or throughput.
PolarDB shows that a Paxos variant can also preserve WAL order by agreeing on durable positions.
None of these protocols automatically undoes PostgreSQL page writes, supplies missing archive files or closes a client connection.

**Sources:** Ongaro and Ousterhout, [Raft, Fig. 2 and §§5–8](https://raft.github.io/raft.pdf); Lamport, [Paxos Made Simple, §§2.2–2.5 and 3](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf); Liskov and Cowling, [Viewstamped Replication Revisited, §§4–5 and 8](https://www.cs.princeton.edu/courses/archive/fall19/cos418/papers/vr-revisited.pdf); [physical WAL precedents](#5-physical-wal-precedents).

## 8. Log alternatives and failure tests

The [question register](../../open-questions.md) gives the status of Q1–Q20. Compare these representations under the same election and durability rules.

1. **Physical WAL as the replicated log.** Map each logical entry to one complete WAL record. Batch only for transport and flushing.
   Specify term boundaries, how to identify a matching prefix and how to persist votes, membership and term changes without user writes.
   Avoid duplicating WAL payloads. A single payload log still needs durable consensus metadata.
2. **A separate consensus log of WAL positions.** Keep physical streaming. Bind each decision to a history, a term and an end LSN.
   Require voters to persist the matching WAL prefix before acknowledging the position.
   Test crashes between the two writes and retention of both logs across checkpoints.

For each representation, compare preventing divergent page writes with repairing a fenced former primary.
These are independent decisions. Do not equate an LSN with a Raft index or a PostgreSQL timeline with an election term.

**When must WAL reach disk?** PostgreSQL 18.0 [inserts WAL records into shared buffers](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L22-L25).
On the [ordinary synchronous commit path](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1498-L1508), it flushes through the transaction's commit record before recording local commit status.
[Group commit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L2815-L2825) lets several transactions share one flush.

Here, **flush** means that the bytes survive power loss. An ordinary file write can leave data in the operating system's cache.
With `fsync=on`, PostgreSQL [uses synchronized writes or requests a separate file sync](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8751-L8780).
This assumes the storage device honors those requests. Ordinary shared memory can hold pending batches but cannot serve as a durable copy.

In the proposed durable Raft design, **a replica must persist the WAL before its acknowledgement counts toward a quorum**.
For example, etcd Raft [delays append responses until persistence](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L571-L578), including [the leader's own acknowledgement](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L835-L840).
If A and B have already flushed a current-term batch, confirming that majority does not require another flush of the same bytes.
Durable election metadata and database page writes have separate requirements.

**Keep transport independent of consensus.** PostgreSQL 18.0's primary [streams through the local flush position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3190-L3199).
The receiver [flushes the bytes, wakes recovery and sends feedback](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L989-L1027).
If the sender waits for consensus before sending new WAL, a follower cannot receive the bytes needed to confirm consensus.
Keep local flush progress available to transport. Use separate evidence of commitment for replay and visibility.
Also test a [stream ending in a partial record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3232-L3240). A durable byte position alone does not establish a safe replay boundary.

| Failure or requirement | What the next design must demonstrate |
| --- | --- |
| A loses quorum with X only on A | No client success or visibility of X to another transaction. A cannot serve fresh primary reads. Cancellation and restart cannot bypass these rules. |
| A fails after X commits on A and B, before replying | B and C preserve X. The client may not know the outcome. Do not promise exactly-once retries. |
| B and C can communicate but the archive is unavailable | Measure election, WAL catch-up, history lookup and first successful write separately. Refuse unsafe promotion if required WAL is missing. |
| A returns with divergent pages | Preserve timeline histories and pre-fork WAL for `pg_rewind`. Document any missing hook. Keep A offline until repair or rebuild. |
| Membership changes while a node fails | Show which voter sets must agree at each step. Preserve safety even when writes must stop. |
| All nodes restart | Recover durable terms, votes and WAL prefixes before serving traffic. Prevent a restored backup from assuming a live voter's identity. |

**Decision criteria:** Prefer direct WAL if it can establish prefix identity and safe recovery without a second payload log.
Keep the position-log alternative if it makes the ordering and recovery rules easier to verify.
Reject either design if it requires an external election service, weakens safety or changes normal behavior when disabled.
Preserve physical backups, PITR, client protocols and transaction snapshots. Resolve the [SQL boundary](#3-where-visibility-can-escape) explicitly.

After architecture selection, model these cases in TLA+ before implementation.
For later benchmarks, hold hardware, network, workload and durability targets constant.
Compare throughput, commit latency distributions, WAL and metadata bytes, CPU, memory, disk use and recovery times against [the baseline](#2-postgresql-baseline).
No performance ranking follows from this source review.

**Sources:** [Agreed research scope](../../architecture/replication-reliability.md#7-agreed-research-scope), [physical recovery constraints](../../architecture/replication-reliability.md#8-can-wal-serve-as-the-raft-log), [visibility analysis](#3-where-visibility-can-escape), [membership rules](#4-raft-mechanisms-to-reuse), [physical WAL precedents](#5-physical-wal-precedents), [protocol comparison](#7-protocol-comparison).
