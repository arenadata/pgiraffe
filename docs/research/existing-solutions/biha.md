# Postgres Pro BiHA: integrated high availability and physical WAL

## 1. Findings

**BiHA is the closest of the three references for packaging and automatic failover.**
Postgres Professional explicitly describes an [extension, core patches and a background worker](#2-extension-and-core).
It also describes Raft-based election concepts and separately configurable physical replication.
An election majority does not establish that a majority stored a particular transaction.

```text
                  Control channel: heartbeats, roles, votes
             +-----------------------------------------------+
             |                       |                       |
       A: leader                B: follower             C: follower
             |                       ^                       ^
             +---- physical WAL -----+-----------------------+
             |                       |                       |
             +---- replies from configured synchronous nodes-+
```

The diagram shows a single segment with three data nodes. In this example both followers connect directly to A.
See [the three thresholds](#3-three-different-thresholds), [election and fencing](#4-elections-and-fencing), [membership and referees](#5-membership-and-referees), and [repair and restore](#6-repair-and-restore).
The [failure traces](#7-failure-traces-and-observations) show which claims need experiments.
The [comparison](#8-what-to-reuse) identifies decisions to evaluate alongside Neon and PolarDB.
The [component classification](#deployment-and-adoption) separates the vendor design from the proposed changes to upstream PostgreSQL.
The [four architecture questions](#9-four-architecture-questions) cover WAL, clients, bootstrap, and membership together.

**Evidence boundary.** This study uses the English Postgres Pro Enterprise 18 manual, labeled 18.6.0 when reviewed.
It covers a single segment unless explicitly stated. No matching public BiHA implementation tree was available for source-level verification.
The traces below describe documented behavior and derived test cases. They are not measurements or a reconstruction of private C code.

**Sources:** [Enterprise 18, Chapter 27](https://postgrespro.com/docs/enterprise/18/biha-solution#BIHA-SOLUTION), [architecture](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ARCHITECTURE), [elections](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ELECTIONS), [replication configuration](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION).

## 2. Extension and core

The vendor calls the complete solution **BiHA** and the preloaded extension `biha`.
The [product description](https://postgrespro.com/docs/enterprise/18/biha-solution#BIHA-SOLUTION) explicitly includes core patches, `biha-background-worker`, a SQL interface and `bihactl`.
This is evidence for a hybrid implementation. It does not show that the same extension runs on stock PostgreSQL.

### Deployment and adoption

The vendor says that BiHA needs no additional external cluster software.
The [administration utility](https://postgrespro.com/docs/enterprise/18/biha-solution#BIHA-SOLUTION) is a separate program. The server worker coordinates the nodes.

| Component | BiHA deployment (vendor documentation only) | Proposed use in pgiraffe |
| --- | --- | --- |
| `biha`, SQL interface and worker | Vendor extension in a modified server. Compatibility with stock PostgreSQL is unknown. | Use a [stock PostgreSQL extension](../../architecture/extension-feasibility.md#2-extension-components) for heartbeats, elections and status. Persist votes before replies. |
| Server patches | PostgreSQL core modification. The manual does not assign individual checks to patches. | Test [narrow core changes](../../architecture/extension-feasibility.md#6-implementation-choice) for transaction decisions, fresh snapshots, replay and promotion. |
| Physical streaming, slots and strict [`ANY 1`](https://www.postgresql.org/docs/18/runtime-config-replication.html#GUC-SYNCHRONOUS-STANDBY-NAMES) | [Stock PostgreSQL features](https://www.postgresql.org/docs/18/warm-standby.html#SYNCHRONOUS-REPLICATION). BiHA manages the configuration. | Reuse transport and flush reports. The worker must identify the active voters, term and matching WAL history before counting replies. |
| [Relaxed `MIN 0`](#3-three-different-thresholds) | Vendor server syntax. The exact patch is unknown. | Exclude it from protected commits. Loss of a durable majority must stop commitment. |
| `bihactl` and [Enterprise rewind](#6-repair-and-restore) | External utility processes. `--biha` is a vendor change to the rewind tool. | Use external tools for setup and offline repair. Verify identity and history before the worker can vote again. |

### Initialization and persistent state

[`bihactl` prepares the instance](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-POSTGRES-CONFIGURATION).
It preloads `biha`, creates `biha_db`, roles and configuration includes, and sets up automatic slot management.
BiHA manages `primary_conninfo`, `primary_slot_name` and `synchronous_standby_names`. It keeps these settings in shared memory and `pg_biha/biha.conf`.
Changes trigger a configuration reload. The extension also uses `pg_biha/biha.state` for internal state.
The [rewind results](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MONITORING-REWIND-RESULTS) and [trim boundaries](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MONITORING-WALTRIM-PARAMETERS) are examples of documented fields.

Startup uses `standby.signal` to start read-only. The leader removes it when it reaches `LEADER_RW`.
The [status view](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-STATUS-V-VIEW) distinguishes early startup, database consistency, role selection and admission of writes:

| State | What it establishes |
| --- | --- |
| `PRESTARTUP` | Heartbeats can run and a scheduled rewind can execute. |
| `STARTUP` | BiHA waits for PostgreSQL startup to reach consistency. |
| `CSTATE_FORMING` | Nodes exchange heartbeats to determine their next roles. |
| `LEADER_RO` / `LEADER_RW` | Holding leadership and accepting writes are distinct conditions. |
| `NODE_ERROR` | The node cannot vote or serve reads. Repair depends on the cause. |

These are observable states, not a claim that every transition visits every row.
The manual does not establish where a vote becomes durable, how a torn state-file write is detected, or whether configuration changes use dedicated WAL records.
In particular, a SQL view that reports a term does not prove that a system catalog stores the authoritative vote.

### Coordination

The [logging reference](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-LOGGING) identifies four components.
These are logical responsibilities, not necessarily four operating system processes.

| Log tag | Component | Responsibility |
| --- | --- | --- |
| `BCP` | Control channel | Exchange service information between nodes. |
| `NC` | Node Controller | Decide how the node should operate. |
| `PGC` | Postgres Controller | Manage PostgreSQL settings, WAL senders and receivers to reach the required state. |
| `BC` | Config Controller | Synchronize configuration across nodes. |

**Reuse:** Separate the elected role from the database state. Expose both through SQL.
Do not let user callbacks delay election processing. BiHA [runs callbacks serially and cannot change state during their execution](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CALLBACKS-CONSIDERATIONS-AND-LIMITATIONS) until completion or timeout.
Compare this constraint with the [worker and startup design](../../architecture/extension-feasibility.md#2-extension-components).

**Sources:** [Configuration and service files](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-POSTGRES-CONFIGURATION), [component logging](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-LOGGING), [status and monitoring](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-MONITORING-FUNCTION).

## 3. Three different thresholds

Only the first and third rows below count votes or acknowledgements. The middle row is a liveness threshold.

| Question | BiHA control | Example with data nodes A, B and C |
| --- | --- | --- |
| Who can win an automatic election? | [`biha.nquorum`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-NQUORUM-CONFIGURATION-PARAMETER) | With 2, the candidate needs two votes. |
| When may the leader accept writes? | [`biha.minnodes`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-MINNODES-CONFIGURATION-PARAMETER) | With 2, two eligible nodes must be operational. This does not confirm a specific LSN. |
| Which remote copies must confirm a commit? | [`synchronous_standby_names` and `synchronous_commit`](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION) | With `ANY 1`, B or C must reply on the normal synchronous path. A is the local copy. |

### Commit trace

1. A generates WAL, including X's commit record. Followers receive physical WAL and replay it.
2. With the [default asynchronous configuration](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION), A can return success before either follower stores X.
   The default `synchronous_commit=on` does not by itself select any synchronous followers.
3. With [one required synchronous standby](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-ENABLING-SYNC-REPLICATION), the ordinary commit path waits for one eligible follower.
   If B confirms X, C can still lack it. Commit confirmation does not mean every follower applied X.
4. On failover, the survivors must preserve the history that contains X. The [election rules](#4-elections-and-fencing) guide candidate choice.
   The manual does not specify a Raft commit index that bounds the replay of all WAL.

For logged changes, the [local write-ahead rule](https://postgrespro.com/docs/enterprise/18/wal-intro.html#WAL-INTRO) protects page writes with local WAL. It does not require the data pages to reach disk at commit.
Let Q be the end of X's commit record on the selected history.
Under strict `ANY k`, the normal synchronous path needs the relevant position at or beyond Q from `k` eligible direct standbys.
The leader's flush does not count as a standby reply. One reply can cover many transactions.

| [`synchronous_commit` at commit](https://postgrespro.com/docs/enterprise/18/runtime-config-wal#GUC-SYNCHRONOUS-COMMIT) | Normal completion with eligible synchronous standbys and working durable storage |
| --- | --- |
| `off` | Success can precede local WAL flush. |
| `local` | Local WAL flush, no remote confirmation. |
| `remote_write` | Local flush and remote filesystem write. The standby OS can still lose buffered data. |
| `on` | Local flush and remote durable flush. Replay can lag. |
| `remote_apply` | Remote durable flush and replay. Existing snapshots need not see X. |

These are Enterprise server settings. The cited BiHA documentation does not establish whether a cluster can prohibit every per-transaction override.
The [server's restart caveat](https://postgrespro.com/docs/enterprise/18/warm-standby#SYNCHRONOUS-REPLICATION-HA) is important: after a crash during a synchronous wait, local recovery can mark X committed even if a standby lacks it.
This does not prove that BiHA reopens that node for reads. Test the order of recovery, fencing and snapshot admission.

**Verified upstream behavior only.** In PostgreSQL 18.0, [a user cancellation can end the synchronous wait after local commit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L311-L325).
The server issues this warning detail:

```text
The transaction has already committed locally, but might not have been replicated to the standby.
```

This explains why the [cancellation test](#7-failure-traces-and-observations) records both the client result and a second session's view.
The vendor patches may change this path. The manual does not settle that question.

**Configuration matters.** The vendor documents enabling synchronous mode as irreversible for the cluster.
Administrators can still [change the synchronous set](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MANAGING-REPLICATION) or [relax the minimum](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RELAXED-SYNC-REPLICATION).
For example, the manual shows:

```conf
ANY 1 MIN 0 (biha_node_1,biha_node_2,biha_node_3)
```

This is Postgres Pro syntax. A minimum of zero permits operation without a synchronous standby under the relaxation policy.
It does not remove the independent leader availability check. Do not use this setting as evidence for zero loss.

**Sources:** [Physical replication](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ARCHITECTURE), [replication configuration and defaults](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION), [relaxed mode example](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RELAXED-SYNC-REPLICATION).

## 4. Elections and fencing

### From missing heartbeats to a new leader

1. Each node tracks peer heartbeats. The default [period](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-HEARTBEAT-SEND-PERIOD-CONFIGURATION-PARAMETER) is 1,000 ms and the default [miss limit](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-HEARTBEAT-MAX-LOST-CONFIGURATION-PARAMETER) is 10.
   Their product is a 10-second detection interval, not a bound on total failover time.
2. A writable leader also checks [replication slot progress](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-NO-WAL-ON-FOLLOWER-CONFIGURATION-PARAMETER). The default no-progress timeout is 20 seconds.
   Both missing heartbeats and lack of slot progress matter to this decision. Different nodes can have different views of connectivity.
3. [Eligible followers](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ELECTIONS) consider the greatest LSN, voting permission, leadership permission and required votes.
   If a [non-candidate has the most WAL](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-CAN-BE-LEADER-CONFIGURATION-PARAMETER), candidates attempt to fetch missing data.
   In synchronous clusters, [priority](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-PRIORITY-CONFIGURATION-PARAMETER) changes the delay before candidacy. The vendor recommends all followers be synchronous for that feature.
4. The winning group advances the term. Followers attach to the new leader. The old leader learns of the higher term when it reconnects and becomes a follower.

The vendor explicitly attributes **quorum and term** to Raft. It does not document the full Raft vote predicate, durable vote ordering or a per-record term lookup.
Across divergent branches, the largest LSN alone cannot prove that a candidate contains a previously acknowledged transaction.
This is an evidence gap, not an observed BiHA failure.

### A stalled worker is a different failure

If the worker stops responding, the [watchdog timeout](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-WATCHDOG-TIMEOUT-CONFIGURATION-PARAMETER) defaults to two seconds.
The [hanging prevention mechanism](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-HANGING-PREVENTION) temporarily blocks ordinary queries. The manual exempts `pg_monitor` and `$BIHA_USER`.
After five timeout intervals, the next query can trigger an attempt to terminate the stalled worker and restart backends.
This local check does not establish current quorum contact. Nor does it establish a fresh snapshot for each primary read.

**Reuse:** Test a live but isolated worker separately from a stalled worker on a connected host.
Measure when existing sessions lose write access, when B and C admit writes, and when A stops serving fresh reads.
Do not infer the order of those events from heartbeat settings alone.

**Sources:** [Election example](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ELECTIONS), [peer detection](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-NO-WAL-ON-FOLLOWER-CONFIGURATION-PARAMETER), [watchdog behavior](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-HANGING-PREVENTION).

## 5. Membership and referees

### Three nodes do not always mean three data copies

Compare A as primary, B as a data follower and C in one of three roles.
Assume `nquorum=2`, `minnodes=2`, strict `ANY 1`, `synchronous_commit=on`, and an eligible C when it stores WAL.

| C's role | Can vote? | Can confirm WAL if B fails? | Can replace A as primary? |
| --- | --- | --- | --- |
| Eligible data follower | Yes | Yes | Yes |
| `referee` | Yes | No | No |
| `referee_with_wal` | Yes | Yes, but not with `remote_apply` | No |

The [plain referee](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-REFEREE) can let A meet the operational threshold after B fails.
Nevertheless, no remaining standby can confirm X. A write can start and then wait indefinitely.
The [WAL-bearing referee](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-SYNCHRONOUS-REPLICATION-AND-THE-REFEREE) stores WAL without applying ordinary user data.
If A then fails and B returns, B may need missing WAL from C before it can lead.
A vote from C alone is not evidence that B has applied X.

### Changing the voter set

The [administration procedure](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CHANGING-CLUSTER-COMPOSITION) adds physical nodes through `bihactl node add`.
[Removal](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-REMOVE-NODE-FUNCTION) requires a stopped node without children and a call on the leader.
The operator must review the [election threshold](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-CLUSTER-VARIANTS) and [synchronous set](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-MANAGING-REPLICATION).
The [configuration view](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-CONFIG) exposes a configuration version. It does not specify when each voter starts enforcing that version.

**Inference:** In a fixed four-voter set, a threshold of two permits disjoint pairs. A strict majority requires three.
Even strict majorities in each set do not make a direct transition from ABC to ABD safe.
The manual does not establish [joint consensus](consensus-comparison.md#membership-and-joint-consensus).
Test a partition while replacing C with D. Record the old and new voter lists, configuration versions and which acknowledgements count.

### Planned versus automatic transitions

The [manual switchover](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-SWITCHOVER) ignores `nquorum`.
The nominee enters `FOLLOWER_OFFERED`. Elections stop, the current leader becomes read-only, and the nominee seeks the latest replication source.
The vendor recommends a checkpoint first. A successful planned change does not test the automatic election path.
[Service mode](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-SERVICE-MODE) also suspends elections while WAL receipt continues.

In [multi-segment clusters](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-GEOGRAPHICAL-DISTRIBUTION-AND-DISASTER-RESILIENCE-LIMITATIONS), automatic elections remain within a segment.
Changing the leader segment requires manual intervention. The three-zone baseline therefore uses three voters in one segment.

**Sources:** [Referee modes](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-REFEREE), [cluster composition](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CHANGING-CLUSTER-COMPOSITION), [membership configuration](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-SET-NQUORUM-AND-MINNODES), [manual switchover](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-SWITCHOVER).

## 6. Repair and restore

**Demotion changes the role. Repair changes the data.** The returning leader can no longer write, yet still have a divergent WAL suffix.

1. **Determine what diverged.** With [`biha.autowaltrim` enabled by default](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-AUTOWALTRIM-CONFIGURATION-PARAMETER), BiHA can locate the last common point and check the extra records.
   [Trimming is restricted to redundant heartbeat records](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-AUTOMATIC-CLUSTER-SYNCHRONIZATION-AFTER-FAILOVER).
   The manual warns that a failure during an incorrect trim can lose WAL. Do not generalize this operation to arbitrary uncommitted changes.
2. **Rewind when necessary.** [`biha.autorewind` defaults to false](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-AUTOREWIND-CONFIGURATION-PARAMETER).
   When enabled, automatic rewind requires a successful dry run. The old node is the target and the current leader is the source.
   The [Enterprise `pg_rewind --biha` option](https://postgrespro.com/docs/enterprise/18/app-pgrewind#APP-PGREWIND) preserves BiHA configuration and puts the node in `CSTATE_FORMING`.
   This is a product-specific option, not a command for stock PostgreSQL.
3. **Stop when evidence is inadequate.** A failed trim or rewind can leave the node in `NODE_ERROR`.
   [Recovery pauses and the WAL receiver stops](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RESTORING-NODE-IN-NODE-ERROR).
   Preserve the old WAL before repair. Inspect the error, repair the cause and rebuild from a trusted copy if required.
   Do not treat clearing an error flag as proof that the histories match.

**Retention is part of recovery.** BiHA [maintains slots on all nodes](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-POSTGRES-CONFIGURATION) to retain WAL for the slowest peer.
The setup defaults are `max_slot_wal_keep_size=5GB` and `wal_keep_size=1GB` unless already configured.
The first can limit catch-up; the second helps retain WAL for rewind. Neither is a time guarantee.
At 100 MiB/s, 1 GiB represents about 10 seconds of WAL generation. Actual retention also depends on checkpoints, slots and other WAL consumers.
The vendor [discourages `restore_command` in a live BiHA cluster](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-A-BIHA-CLUSTER-PREREQUISITES-AND-CONSIDERATIONS).
This does not establish that promotion or repair succeeds with missing WAL during an archive outage.

**Backups and PITR.** The [restore procedure](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RECOVERY) separates a restored instance from the live cluster before startup.
Remove the BiHA configuration include and preload entry on that copy. To rejoin, synchronize it as a streaming standby, stop it and convert it with `bihactl`.
The design must solve the same identity problem. If a custom resource manager owns WAL records, [removing its library may prevent recovery](https://www.postgresql.org/docs/18/custom-rmgr.html).
Separate the ability to decode old WAL from permission to vote, contact peers or accept writes.

**Sources:** [Automatic synchronization](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-AUTOMATIC-CLUSTER-SYNCHRONIZATION-AFTER-FAILOVER), [Enterprise rewind](https://postgrespro.com/docs/enterprise/18/app-pgrewind#APP-PGREWIND), [recovery from backup](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-RECOVERY), [upstream rewind constraints](../../architecture/replication-reliability.md#8-can-wal-serve-as-the-raft-log).

## 7. Failure traces and observations

These are proposed experiments, not observed failures. Start with three data nodes in one segment, A leading, `nquorum=2` and `minnodes=2`.
Record the identity of each successful client transaction outside the cluster. Compare it with the surviving rows after recovery.

| Experiment | Expected distinction | Evidence to collect |
| --- | --- | --- |
| Delay replication to B and C without blocking heartbeats. Stop A after X succeeds. | Default asynchronous replication permits both survivors to lack X. With strict `ANY 1` and `on`, a normal success requires one remote flush. | A's reply and B/C flush positions on the same history. |
| Let B flush X while C lags. Fail A. | B and C have enough votes. C must not become writable without X. | Candidate, term, timeline, source of catch-up WAL and first successful write. |
| Block both standby replies, then cancel A's waiting commit. | A can still see two live peers. Test whether a warning ends the wait and whether a second session sees X. | Client protocol result, fresh snapshots, remote flush positions and behavior after restart. |
| Isolate A with an existing client. Separately interrupt only control traffic and only WAL traffic. | Heartbeat loss, transport loss and a stalled worker exercise different mechanisms. | Last successful write and fresh read on A, first successful write on B or C, terms and slot progress. |
| Restart A with a heartbeat-only suffix, then repeat with a user change. | Only the first suffix qualifies for heartbeat trimming. | Common timeline, trim range, rewind status, target pages and retained WAL. |
| Restore an old backup with the live cluster online. | The restored copy must not vote under a duplicated identity. | Network isolation, worker activation, recovery progress and explicit readmission. |

### Observation queries

Run the following read-only queries in `biha_db` with the required monitoring privileges.
Capture each reachable node's view. A single observer cannot establish the exact time that a partitioned peer lost authority.

```sql
SELECT id, leader_id, term, online, state, last_known_state, since_last_hb
FROM biha.status_v ORDER BY id;

SELECT id, term, nquorum, minnodes, can_vote, can_be_leader, mode, config_version
FROM biha.config() ORDER BY id;

SELECT id, biha_state, pg_state, online, startup_progress
FROM biha.monitoring() ORDER BY id;

SELECT application_name, state, sync_state, sent_lsn, write_lsn, flush_lsn, replay_lsn
FROM pg_stat_replication ORDER BY application_name;
```

The last view shows direct downstream connections. A listed quorum candidate does not prove which peer confirmed X.
On a failed node, inspect [`biha.error_details()`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-ERROR-DETAILS-FUNCTION) for the LSN range, timeline IDs and replay position.

### Regression cases from release notes

- [Enterprise 18.3.1](https://postgrespro.com/docs/enterprise/18/release-proee-18-3-1#RELEASE-PROEE-18-3-1-OVERVIEW) fixed a lower-LSN vote during `CSTATE_FORMING` and incorrect timeline selection after a worker restart without `standby.signal`.
  Test elections before the restarted worker has reconstructed its state.
- [Enterprise 18.4.1](https://postgrespro.com/docs/enterprise/18/release-proee-18-4-1#RELEASE-PROEE-18-4-1-OVERVIEW) fixed a plain referee's higher LSN blocking failover.
  Keep voting permission separate from the ability to supply user WAL.

These are historical fixes, not claims that the reviewed release still has those faults.

**Sources:** [Status view](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-STATUS-V-VIEW), [configuration](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-CONFIG), [monitoring](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-MONITORING-FUNCTION), [replication positions](https://postgrespro.com/docs/enterprise/18/monitoring-stats#MONITORING-PG-STAT-REPLICATION-VIEW), release notes linked above.

## 8. What to reuse

| Design question | BiHA | Neon | PolarDB |
| --- | --- | --- | --- |
| Where does consensus meet PostgreSQL? | [Preloaded extension, worker and core patches](#2-extension-and-core) | [Compute proposes WAL to independent safekeepers](neon.md#1-wal-and-durability) | [PostgreSQL streams WAL and X-Paxos records positions](polardb.md#1-from-wal-to-a-consensus-entry) |
| What establishes durability? | [Configurable standby replies, separate from elections](#3-three-different-thresholds) | [Quorum of durable WAL record boundaries](neon.md#1-wal-and-durability) | [Durable WAL before a matching consensus entry](polardb.md#2-from-follower-disk-to-committed-wal) |
| How is leadership established? | [Eligible candidates, WAL position, votes and terms](#4-elections-and-fencing) | [Proposer votes and donor term history](neon.md#3-election-and-fencing) | [Term and log freshness checks with a PostgreSQL role transition](polardb.md#4-election-and-leadership-change) |
| What happens during membership changes? | [Managed thresholds; joint-majority rule unverified](#5-membership-and-referees) | [Two majorities in joint mode](neon.md#4-membership) | [Learner catch-up and configuration entries](polardb.md#5-membership) |
| What happens to divergent state? | [Heartbeat-only trim, rewind or restore](#6-repair-and-restore) | [Select WAL history and bootstrap compute](neon.md#5-recovery-and-bootstrap) | [Restrict page persistence](polardb.md#3-sql-visibility-and-page-writes) and [bound replay](polardb.md#6-replay-and-rejoin) |

**Recommendations for the upstream design:**

1. Use BiHA's distinction between role, database readiness and write admission. Expose all three even when an election has finished.
2. Bind every protected acknowledgement to a durable prefix. Do not substitute peer health or election votes for a WAL confirmation.
3. Track voting, leadership eligibility, WAL storage and replay as separate capabilities. Begin with three full data voters.
4. Preserve voter identity through rewind and suppress live membership on a restored copy. Keep WAL decoding available during isolated recovery.
5. Test the worker, the database server and the network independently. A worker restart must not reopen writes under stale authority.

### Acceptance criteria for pgiraffe

Apply the [agreed scope](../../architecture/replication-reliability.md#7-agreed-research-scope) to three full voters, one per zone.
These are proposed checks, not BiHA guarantees.

- **Partition:** Only the connected pair may commit new writes. If all three lose contact, none may commit.
  Test existing sessions before the heartbeat timeout expires. A timeout cannot substitute for agreement on X.
- **Visibility:** X must see its own writes. Require durable quorum commitment before client success or visibility to another transaction.
  Check both conditions independently, including prepared transactions.
- **Reads:** Before a fresh primary snapshot, confirm authority with a quorum and apply the required committed prefix.
  Preserve existing snapshots. Permit explicitly stale replica reads. A healthy watchdog cannot prove freshness.
- **Promotion:** With the archive offline, verify the winning history before replay passes its confirmed boundary or promotion creates a new timeline.
  If required WAL is missing, keep writes closed. Measure the delay separately from safety.
  [Stop and rewind the former primary](../../decisions/former-primary-rejoin.md) or rebuild it before readmission.
- **Membership:** Compare [Neon's joint majorities](neon.md#4-membership) with one voter change at a time.
  Test a crash between changes. Verify that every new quorum preserves earlier commits and measure any write interruption.

**Still unverified for BiHA:** persistent vote ordering, the precise LSN used for elections, joint membership safety, per-snapshot authority checks, cancellation behavior, and whether consensus gates page writes or all replay.
The public architecture is useful evidence for a hybrid implementation. It does not resolve these [core integration questions](../../architecture/extension-feasibility.md#6-implementation-choice).

**Sources:** [BiHA architecture](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ARCHITECTURE), [Neon study](neon.md), [PolarDB study](polardb.md), [project requirements](../../architecture/replication-reliability.md#7-agreed-research-scope).

## 9. Four architecture questions

1. **Raft log and PostgreSQL WAL.** The vendor documents Raft-based election terms and voting alongside [physical WAL streaming](#4-elections-and-fencing). WAL receipt, write, flush, and replay retain their PostgreSQL meanings. The manual exposes no separate Raft log head, WAL commit index, or consensus apply position. [Normal synchronous commit](#3-three-different-thresholds) waits for the configured standby write, flush, or replay positions. The wait does not establish a barrier on local flush, WAL delivery, or standby replay. Default asynchronous replication does not require remote confirmation. For a suffix already reflected in pages, see [rewind, restore, and `NODE_ERROR`](#6-repair-and-restore). Heartbeat-only trimming does not repair arbitrary user changes. The vendor patches' exact replay and commit checks are unknown.

2. **Clients after primary change.** BiHA detects failure and elects a replacement. The optional [proxima extension](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-CONSIDERATIONS-AND-LIMITATIONS-BIHA) receives BiHA callbacks and [routes write connections to `LEADER_RW`](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-LOAD-BALANCER). The vendor shows a [multi-host libpq connection to proxy ports](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-CONNECTION-PSQL-LIBPQ). A proxy session stays on its assigned node and disconnects if that node fails. Without proxima, an external router can use [leader and write-readiness callbacks](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CALLBACKS). The application or pool opens a new connection. An open transaction cannot resume on that connection, and the application must restore required session state. For a lost `COMMIT` reply, use the [client retry contract](postgresql-synchronous-replication.md#client-retry-contract).

3. **Initial state and catch-up.** [`bihactl node add`](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-ADDING-FOLLOWER) copies the leader into an empty data directory. The [command reference](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD) documents retention of required WAL on the leader during the copy. The tool uses `pg_basebackup` with `--slot=SLOT_NAME --wal-method=stream`, or `pg_probackup` with `--stream --slot=SLOT_NAME`. The operator starts the follower separately. Recovery starts from the backup's checkpoint redo point and needs WAL through backup completion and into streaming. The reference does not establish how the slot protects the interval after the copy or across a leader failure. If retention removes required WAL, [replication stops and the lagging node enters `NODE_ERROR`](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-POSTGRES-CONFIGURATION). [Recovery pauses, and the node cannot vote or serve reads](#6-repair-and-restore). Automatic reseeding is unverified.

4. **Live voter changes.** The [documented procedure](#5-membership-and-referees) adds one follower at a time and removes a stopped node without children from the running leader. [`bihactl node add --can-vote=false`](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD-CAN-VOTE) adds a follower that cannot vote or stand for election. Voting defaults to enabled. The [separate setter](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-SET-CAN-VOTE) lets the operator enable voting later. This separates initial data transfer from voting. Automatic catch-up checks and the point when peers start or stop counting its votes are unverified. The operator reviews `nquorum`, `minnodes`, and the synchronous set separately. The [removal timeout](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-ASYNCACTION-TIMEOUT-CONFIGURATION-PARAMETER) can end the SQL command. The manual [warns that configuration changes can miss a node in `NODE_ERROR`](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-CLUSTER-CONFIGURATION-PARAMETERS) and does not establish rollback or completion after a timeout. An unreachable node is not necessarily stopped. To remove the leader, first perform a [switchover, which ignores `nquorum`](#5-membership-and-referees), then stop and remove the former leader. Joint voting, an atomic restart procedure for an interrupted change, and uninterrupted writes are unverified.

**Sources:** Enterprise 18 setup, administration, reference, `bihactl`, and proxima manuals; implementation evidence limits in [Findings](#1-findings).
