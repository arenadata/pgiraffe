# BiHA architecture analysis

English | [Русский](architecture-analysis.ru.md)

The [architecture](architecture-overview.md) has two inter-node paths. BiHA coordinates leadership and PostgreSQL state. Physical streaming carries the data, with an optional remote wait at COMMIT. The analyses below separate **documented mechanisms**, **inferences**, and **unknown implementation details**. They do not establish a source-verified BiHA safety proof.

## 1. WAL and consensus boundaries

**Documented:** A primary generates WAL. A physical follower receives bytes, writes them, flushes them and replays complete WAL records. On the primary, the write-ahead rule requires local WAL flush before the associated dirty pages can reach disk. That local rule does not require remote confirmation. For a logged transaction in strict synchronous mode, normal COMMIT completion can require remote progress through the end of its commit record. A confirmation can cover many transactions on the same history.

| Survey boundary | BiHA evidence |
| --- | --- |
| Received / Log Head (`lastLogIndex`) | PostgreSQL has local WAL end and receive, write and flush positions. No corresponding BiHA Raft-log index is documented. |
| Raft Commit Barrier (`commitIndex`) | The manual specifies a wait at normal COMMIT completion. It does not expose a term-bound chosen WAL prefix. No barrier on WAL delivery, local flush completion or dirty-page persistence is established. |
| Raft Apply Barrier (`lastApplied`) | PostgreSQL exposes the replay LSN. `remote_apply` can wait for standby redo; it does not establish that a consensus apply cursor caps that redo. |

**Documented:** `biha.nquorum` controls automatic election votes. `biha.minnodes` controls how many eligible operational nodes the leader needs to admit writes. The synchronous standby set controls which replies satisfy normal COMMIT. The vendor describes election after missed heartbeats, greatest LSN, eligibility flags and term change. It also describes slot progress as an additional peer-health signal for `LEADER_RW`. Nominal defaults yield 10 seconds for missed heartbeats and 20 seconds for no slot progress. Neither is an end-to-end fencing deadline.

**Unknown:** Which LSN and timeline evidence drive each election predicate, whether a vote is durable before reply, and whether refusal of stale writes precedes promotion in each partition schedule. A healthy local watchdog does not establish quorum authority for a fresh read. The [upstream cancellation finding](../../biha.md#3-three-different-thresholds) shows why local commit and remote confirmation must be measured independently; the equivalent BiHA path is unverified.

**Recovery:** The old primary may already have replayed or persisted changes from the discarded history. BiHA documents locating the common point and trimming only redundant heartbeat records. A user-data suffix may require rewind against the new leader or a fresh copy. A failed repair can leave `NODE_ERROR`, with recovery paused, reception stopped, and reads and votes blocked. The manual does not establish crash-atomic trim or rewind from an arbitrarily interrupted repair. See [returning-node tests](experiments.md#3-former-primary-repair).

**Sources:** [Original study: thresholds](../../biha.md#3-three-different-thresholds), [election and fencing](../../biha.md#4-elections-and-fencing), [repair](../../biha.md#6-repair-and-restore), [vendor peer-health rules](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-NO-WAL-ON-FOLLOWER-CONFIGURATION-PARAMETER).

## 2. Client operation during primary change

**Documented:** BiHA detects failure and elects a replacement. `LEADER_RO` and `LEADER_RW` distinguish an elected leader from a write-ready node. `proxima` integrates through callbacks and directs P2L connections to `LEADER_RW`. Direct connections require client-side primary selection or an external router. Callbacks also distinguish a changed leader from a write-ready leader. They run in sequence and can delay BiHA state changes until completion or timeout.

**Client contract:** The client or pool must open a new connection after a disconnect. An open transaction and its session state cannot move. A COMMIT request without a terminal reply can have succeeded or failed. Check a unique request identifier on the current write-ready leader before retrying. Record the identifier and database effects in the same transaction. This is a proposed application contract; there is no documented BiHA transaction-replay service. See [user experience](user-experience.md).

**Sources:** [Original study: client transition](../../biha.md#9-four-architecture-questions), [callback events and limits](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CALLBACKS), [proxima node affinity](https://postgrespro.com/docs/enterprise/18/proxima#PROXIMA-LOAD-BALANCER), [client retry contract](../../postgresql-synchronous-replication.md#client-retry-contract).

## 3. Initial state and catch-up

**Documented:** Run `bihactl node add` on the future follower with an empty data directory. It copies a physical backup from the leader. The default uses `pg_basebackup` with `--wal-method=stream`, `--checkpoint=fast` and a slot. The `pg_probackup` alternative also streams WAL using a slot. The operator starts the node with `pg_ctl`. Add only one node at a time; wait for the previous node to finish `CSTATE_FORMING`.

**Mechanism:** PostgreSQL recovery starts at the backup checkpoint redo point. It needs a continuous WAL history through backup completion, consistency and ongoing streaming. The slot protects required WAL on the leader during the documented backup path. Catch-up also depends on sufficient retention. BiHA can put a follower in `NODE_ERROR` when it lacks required WAL.

**Unknown:** The initial copy's installation order across a crash, slot handoff after copy or donor change during copy. Neither the backup exit code nor a streaming TCP connection proves that the new node holds the selected history or is ready to vote. See the [bootstrap test](experiments.md#4-bootstrap-and-voter-change).

**Sources:** [Vendor add procedure](https://postgrespro.com/docs/enterprise/18/biha-setting-up-a-biha-cluster#BIHA-SETTING-UP-ADDING-FOLLOWER), [`bihactl node add`](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD), [original study: bootstrap and catch-up](../../biha.md#9-four-architecture-questions).

## 4. Live membership

**Documented:** `bihactl node add --can-vote=false` installs a follower that cannot vote or stand for election. Voting defaults to enabled. `biha.set_can_vote` can grant voting later. Neither `nquorum` nor `minnodes` counts nodes with voting disabled. Synchronous eligibility has a separate configuration. The operator must review all three settings as the topology changes.

Run `biha.remove_node` on the current leader after the target stops and has no children. Unreachability does not establish that the node stopped. To remove the current leader, first complete a switchover, then stop and remove the former leader. A manual switchover ignores `nquorum`. If a configuration operation times out or misses a node in `NODE_ERROR`, compare status and configuration versions on all reachable nodes before deciding what finished.

**Inference:** Even strict majorities of `ABC` and `ABD` can be disjoint (`AC` and `BD`). A displayed configuration version is evidence of reported configuration. It does not establish when the node changes the effective voting set. **Unknown:** joint consensus, automatic catch-up gating before a voting grant, the durable activation point for configuration changes, and recovery of a partial transition without operator action.

**Sources:** [Vendor voting option](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-NODE-ADD-CAN-VOTE), [voting setter](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-SET-CAN-VOTE), [removal prerequisites](https://postgrespro.com/docs/enterprise/18/biha-reference#BIHA-REMOVE-NODE-FUNCTION), [original study: membership and failure limits](../../biha.md#5-membership-and-referees).

## 5. Replication transport and commit wait

**Transport:** The PostgreSQL `walsender` and `walreceiver` processes transfer physical WAL. BiHA manages connections, slots and synchronous settings. The BiHA control channel exchanges service information independently. The product documentation does not describe logical replication or a custom inter-node Raft transport for database writes.

| Operating mode | Normal COMMIT wait and boundary |
| --- | --- |
| Default asynchronous | No remote wait. With `synchronous_commit=on`, local WAL flush is still required. A successful response can precede both followers storing the change. |
| Strict synchronous `ANY k` | PostgreSQL synchronous replication waits for feedback from `k` eligible, directly connected streaming standbys. `remote_write`, `on` and `remote_apply` select remote write, durable flush and replay respectively. `local` and `off` omit remote confirmation; enforcement of session overrides by BiHA is unverified. |
| Relaxed synchronous `ANY k MIN m` | Same physical stream. Vendor policy can confirm with fewer standbys than `k` when some are unavailable. With `MIN 0`, success can lack remote confirmation. `minnodes` still applies independently. |
| Cascading | The upstream follower relays WAL to downstream followers. The relay links are asynchronous. A downstream acknowledgement does not satisfy the primary's direct synchronous wait. |
| Referee modes | A plain referee does not stream user WAL. `referee_with_wal` can receive and confirm WAL at a compatible wait level; it does not confirm `remote_apply`. Neither can become leader. |

**Vendor evidence limit:** The manual describes reuse at the PostgreSQL settings and feedback level. It does not identify the patched wait call sites, the full eligibility predicate or the effect of cancellation. The `bihactl` reference also describes strict mode keeping the leader closed for writes until followers catch up. It does not specify the applicable LSN or distinguish all startup and failover cases. Readiness and per-COMMIT wait are separate observations.

**Sources:** [Vendor replication modes](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION), [strict setup restrictions](https://postgrespro.com/docs/enterprise/18/bihactl#BIHACTL-CLUSTER-INIT-SYNC-STANDBYS-MIN), [cascading caveat](https://postgrespro.com/docs/enterprise/18/warm-standby#CASCADING-REPLICATION), [original study: COMMIT and confirmation modes](../../biha.md#3-three-different-thresholds).

## 6. Log unit, producer and apply

**Database unit:** The transport carries physical WAL bytes by LSN. It does not transmit SQL statements, logical row messages or a list of committed transactions. PostgreSQL execution generates physical WAL records, which can include page images. In the documented replication protocol, `XLogData` carries a start LSN and a byte range of WAL. A record that crosses a WAL page boundary can span messages there. Standby recovery interprets complete records and performs physical redo. For a WAL-bearing referee, ordinary user-data redo is absent; the optional copied `postgres` database can have its own records applied.

**Control unit:** The vendor documents heartbeats, votes, terms and configuration exchange. It also documents redundant heartbeat records that can appear in WAL and qualify for trimming. Their presence does not establish an election-log entry format or prove that elections and user WAL share a Raft log. No public evidence defines a consensus entry, its producer, its persistence order or its state-machine apply operation. The documented scope of the Raft concepts is election control. A WAL confirmation is a PostgreSQL position report.

**Comparison:** [Neon](../../neon.md#1-wal-and-durability) uses safekeepers and durable WAL record boundaries in a Paxos-derived design. [Open PolarDB X-Paxos](../../polardb.md#1-from-wal-to-a-consensus-entry) records WAL positions in consensus descriptors and uses [separate replay bounds](../../polardb.md#6-replay-and-rejoin). Neither model establishes the internals of BiHA.

**Sources:** [Enterprise streaming protocol](https://postgrespro.com/docs/enterprise/18/protocol-replication#PROTOCOL-REPLICATION), [vendor architecture and referee modes](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-REFEREE), [control and WAL components](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-LOGGING), [heartbeat-only trim](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-AUTOMATIC-CLUSTER-SYNCHRONIZATION-AFTER-FAILOVER), [original study: comparison](../../biha.md#8-what-to-reuse).
