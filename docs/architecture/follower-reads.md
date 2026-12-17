# Can followers serve reads without overloading the leader?

**A follower can execute a fresh query if it can serve a protected committed view.** The leader confirms the minimum log position.
The [Raft paper and dissertation](#1-what-raft-says) describe different routing choices. [etcd and TiKV](#2-where-the-read-runs) show how to separate coordination from execution.

```mermaid
flowchart LR
    U["Client"] ==>|Query| B["Follower B"]
    B -.->|Request a safe index| A["Leader A"]
    A -.->|Confirm authority| Q["Quorum"]
    Q -.->|Replies| A
    A -.->|Read index R| B
    B --> V["Wait for local application through R"]
    V --> S["Take a new snapshot and execute locally"]
    S ==>|Rows| U
```

The [physical replication comparison](#3-physical-replicas-and-other-consistency-controls) shows why synchronous writes alone do not guarantee fresh reads.
The [capacity model](#4-what-offloading-can-and-cannot-save) separates leader CPU from network and replay costs.
For [the PostgreSQL proposal](#5-which-read-contract-fits-postgresql), this option requires a readable committed state.
The [leader-only candidate](speculative-replay.md) deliberately permits speculative physical state and therefore needs a different read policy.

## 1. What Raft says

The [extended Raft paper, §8, page 13](https://raft.github.io/raft.pdf#page=13) says: “Clients of Raft send all of their requests to the leader.”
This describes its client protocol. It does not prove that the leader must execute every query.
Even the leader can be stale during a partition. For log-free reads, the paper requires current-term commitment and a leadership check.

Ongaro's [dissertation, §6.4, printed pages 72–73](https://web.stanford.edu/~ouster/cgi-bin/papers/OngaroPhD.pdf#page=91) explicitly proposes follower execution to increase read throughput:

1. The leader must have committed an entry in its current term. This is a prerequisite per term, not a new entry for each read.
2. After receiving the read request, the leader records its committed index R.
3. It confirms authority with a fresh round of majority heartbeat replies. Requests already waiting can share a round.
4. The follower receives R and waits until its state machine has applied at least R.
5. The follower executes the read locally and returns the result. The leader need not receive the query data or the result rows.

The dissertation describes this as an option. It says LogCabin followers did not serve reads in that implementation.
R is a lower bound. It works because canonical Raft applies only committed entries.
An isolated follower cannot obtain a new quorum-backed R. A previous heartbeat alone cannot authorize a new fresh read.

**Sources:** [Raft Figure 2](https://raft.github.io/raft.pdf#page=4), [§8](https://raft.github.io/raft.pdf#page=13), [Ongaro §6.4](https://web.stanford.edu/~ouster/cgi-bin/papers/OngaroPhD.pdf#page=90).

## 2. Where the read runs

The table compares documented modes, not measured performance. Each row describes the named API or deployment.
“Fresh” means a read with the system's stated current-data guarantee. SQL isolation, historical snapshots and linearizable single-key operations are different contracts.

| System | Ordinary route | Can another node execute the read? | What still requires coordination? |
| --- | --- | --- | --- |
| [etcd 3.6](https://etcd.io/docs/v3.6/learning/api/) | `Range` is linearizable by default. | Yes. A serving member can query its local store after the barrier below. `serializable=true` permits a stale local read. | The default path needs a confirmed index and local application. The local option skips that barrier. |
| [TiDB / TiKV](https://docs.pingcap.com/tidb/stable/follower-read/) | Region leader by default. | `tidb_replica_read=follower` can use a follower or learner for a strongly consistent read. The leader is a fallback. | `ReadIndex` confirms progress. [Historical reads](https://docs.pingcap.com/tidb/stable/troubleshoot-stale-read/) can use local safe timestamps after the required log application. |
| [CockroachDB](https://docs.cockroachlabs.com/docs/stable/follower-reads) | Ordinary current reads use the range leaseholder. | A nearby replica can serve a historical read. Global tables also support strong follower reads at higher write cost. | A [closed timestamp and associated applied log position](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer#closed-timestamps) allow historical reads without contacting the leaseholder each time. |
| [YugabyteDB YSQL](https://docs.yugabyte.com/stable/additional-features/follower-reads/) | Tablet leader by default. | Enable `yb_read_from_followers` for read-only work. The closest replica serves a consistent past time, 30 seconds behind by default. | A replica behind the requested safe time can reject the read. The documented retry goes to the leader. |
| [Spanner](https://docs.cloud.google.com/spanner/docs/replication) | [Strong reads by default](https://docs.cloud.google.com/spanner/docs/timestamp-bounds). | A read-only replica can serve strong reads without becoming a voter. Directed reads can select eligible replicas. | Strong reads may contact the leader for a timestamp. The replica supplies the data. A sufficiently old snapshot can avoid that trip. |
| [rqlite](https://rqlite.io/docs/api/read-consistency/) | Default `Weak` forwards to the leader and relies on its local leadership check. | `None` executes on local SQLite, even when disconnected. It can return stale data. | `Linearizable` uses a quorum check and waits for application. Connecting to a follower with the default mode does not move query execution there. |
| [Consul](https://developer.hashicorp.com/consul/api-docs/features/consistency) | HTTP defaults to leader service with a possible stale window. DNS defaults to `stale`. | `stale` allows any server, even without quorum. There is no strict age bound. | `consistent` requires the leader to confirm authority with a quorum. |
| [YDB](https://ydb.tech/docs/en/concepts/transactions) | Serializable transactions by default. | `Stale Read-Only` can read committed data from tablet replicas. | The application accepts possible lag. This mode does not promise the latest write. |

### Source check: etcd does more than forward the request

In etcd 3.6.0 the [Range handler checks the mode, waits if necessary, then calls the local store](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L125-L141).
The server [sends a request-specific read index](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L941-L947).
Its [read loop waits for local application before releasing readers](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L827-L851):

```go
		if appliedIndex < confirmedIndex {
			select {
			case <-s.applyWait.Wait(confirmedIndex):
			case <-s.stopping:
				return
			}
		}
```

Separately, the [Raft library follower handler](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1756-L1769) forwards the index request to the leader.
It receives an index and request context, not a query result. The library citation is a separate source revision.

**Sources:** Official documentation linked per row, etcd `v3_server.go` and etcd Raft `raft.go`. No product benchmark was run.

## 3. Physical replicas and other consistency controls

| System | Documented read behavior | What the application must account for |
| --- | --- | --- |
| [PostgreSQL 18 hot standby](https://www.postgresql.org/docs/18/hot-standby.html) | Read-only queries run locally. [Synchronous `on` waits for flush; `remote_apply` waits for replay on selected standbys](https://www.postgresql.org/docs/18/runtime-config-wal.html). | Another replica can still lag. Existing snapshots remain unchanged. Long queries can delay replay or be canceled. |
| [BiHA Enterprise 18](https://postgrespro.com/docs/enterprise/18/biha-architecture) | Vendor documentation allows read-only transactions and reports on followers. | [Election and replication thresholds differ](../research/existing-solutions/biha.md#3-three-different-thresholds). The documentation reviewed does not establish a per-read quorum barrier. |
| [Neon](https://neon.com/docs/introduction/read-replicas) | Read replicas are asynchronous read-only compute instances. | They are eventually consistent. [Safekeepers](../research/existing-solutions/neon.md#1-wal-and-durability) store WAL, not SQL queries. Scaling compute does not add consensus voters. |
| [PolarDB for PostgreSQL, X-Paxos](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/doc/polardb/ha_paxos.md#L3-L11) | The design describes replay after consensus to keep uncommitted changes hidden from follower users. A logger does not replay. | The [source study](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes) distinguishes commitment from visibility. This does not establish that every query sees the latest commit. |
| [SQL Server Always On](https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/active-secondaries-readable-secondary-replicas-always-on-availability-groups?view=sql-server-ver17) | Readable secondaries support both synchronous and asynchronous commit configurations. | Redo can lag. Microsoft recommends the primary for work that cannot tolerate latency in data visibility. |
| [Oracle Active Data Guard 19c](https://docs.oracle.com/en/database/oracle/oracle-database/19/sbydb/managing-oracle-data-guard-physical-standby-databases.html) | Real-time query supports `STANDBY_MAX_DATA_DELAY`. Default `NONE` does not enforce a limit. Zero requires a primary-equivalent answer or error. | Zero requires synchronized `SYNC` transport, real-time apply and maximum availability or protection mode. A lagging standby can refuse the query. |
| [Amazon Aurora](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Replication.html) | The reader endpoint distributes read-only connections across Aurora Replicas. | Reader lag remains possible. Connection balancing does not distribute each statement on one existing connection. |
| [MySQL Group Replication 8.4](https://dev.mysql.com/doc/refman/8.4/en/group-replication-configuring-consistency-guarantees.html) | `BEFORE` waits for prior transactions before reading. `AFTER` makes a writer wait for application by the other members. | The [default](https://dev.mysql.com/doc/refman/8.4/en/group-replication-system-variables.html) `BEFORE_ON_PRIMARY_FAILOVER` protects the new primary on failover. It does not synchronize every secondary read. |
| [MariaDB Galera](https://mariadb.com/docs/galera-cluster/reference/galera-cluster-system-variables/) | In this multi-primary system, another node can return stale data with `wsrep_sync_wait=0`. Value `1` enables a causal wait for reads. | A write set can be ordered before every node has applied it. Causal visibility does not prevent all SQL isolation anomalies. |
| [MongoDB replica sets](https://www.mongodb.com/docs/manual/core/read-preference/) | Default `primary`. Secondary preferences permit stale results. [Linearizable reads require the primary](https://www.mongodb.com/docs/manual/reference/read-concern-linearizable/). | [Causally consistent sessions with majority concerns](https://www.mongodb.com/docs/manual/core/causal-consistency-read-write-concerns/) can preserve read-your-writes. This does not imply global freshness. |
| [Redis Cluster](https://redis.io/docs/latest/commands/readonly/) | `READONLY` allows potentially stale replica reads. | [The `WAIT` command](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) counts acknowledgements without guaranteeing Raft-style failover safety. This is a contrast, not a Raft implementation. |

**Sources:** Vendor manuals and PolarDB design document linked per row. The [BiHA study](../research/existing-solutions/biha.md) uses vendor documentation, not public implementation code.

## 4. What offloading can and cannot save

**Illustrative CPU model, not benchmark data.** Suppose leader CPU demand is 35 units for writes and replication plus 65 for query execution.
Move 80% of read execution to two equally loaded followers. If coordination adds 4 units on the leader, its demand becomes `35 + 0.2 × 65 + 4 = 52`.
Each follower adds 26 query units to its existing load. These are assumed CPU costs, not a throughput or latency prediction.
Offload helps the leader when the saved query work exceeds the coordination, routing and additional replication work.

- A large scan or aggregation can move CPU, buffer reads and result traffic away from A. Only the read barrier needs A.
- A tiny lookup can cost less than a cross-zone barrier. Batch barriers for requests already waiting. Never authorize a later request with an old check.
- Writes still run on A. If WAL generation or durable quorum latency already limits throughput, moving queries might not help.
- A follower that competes for disk with WAL flush can slow the write quorum. A separate non-voting reader avoids counting it in the write quorum but still needs WAL.
- A sharded system has different leaders per range, Region or tablet. A single physical PostgreSQL WAL group does not inherit that distribution.

**Proposed benchmark.** Use three identical hosts in separate zones and a fixed offered write rate. Compare all reads on A, forwarded reads, committed stale reads and barrier reads.
Run point lookups and large scans separately. Keep the data size, WAL durability and client concurrency constant.
Measure throughput, p50/p99 read and commit latency separately, leader CPU, follower CPU, disk queues, WAL lag, barrier batches and bytes per link.
Repeat with B behind, B isolated and A replaced. Record stale results, cancellations and rejected reads separately from latency.
No existing backup benchmark measures this question.

**Sources:** The workload assumptions above, [Ongaro §6.4](https://web.stanford.edu/~ouster/cgi-bin/papers/OngaroPhD.pdf#page=91) and [PostgreSQL standby conflicts](https://www.postgresql.org/docs/18/hot-standby.html).

## 5. Which read contract fits PostgreSQL?

**Proposal.** Keep client write transactions on A, including their reads. Do not silently move a transaction between servers.
Preserve fixed MVCC snapshots. For a new read-only snapshot, specify the route explicitly:

| Route | Admission rule | If the follower cannot reach the leader |
| --- | --- | --- |
| Fresh leader | Confirm current authority and complete all covered publication decisions before taking the snapshot. | A former leader without a valid proof must not return a fresh result. |
| Fresh follower | Obtain request-bound R, verify matching committed history, finish application through R, then acquire the snapshot. | Fail, wait or retry at an authorized leader. Never silently downgrade. |
| Read-your-writes | Carry a minimum history-bound committed position from an earlier successful write. Wait until local committed application covers it. | Serve only if that requirement is already proven locally. Newer unrelated writes may be missing. |
| Explicitly stale | Use a trusted committed prefix and a new local snapshot. A time bound needs additional evidence. | A local answer can be safe even without quorum. Do not promise bounded age without proof. |

**Critical counterexample.** B receives a valid read index of 100 but has speculatively replayed an uncommitted insert at 110.
`replay >= 100` passes. A new ordinary snapshot on B can include the insert at 110.
The read index specifies a minimum, not a maximum. Even a stale read cannot expose a transaction that the cluster can discard.
Therefore [leader-only speculative replay](speculative-replay.md) cannot safely gain follower reads simply by adding `ReadIndex`.
Use committed-only replay on readable nodes or prove an independent way to isolate all speculative effects.
[Q17](read-index-mvcc.md) tests the limits of native standby snapshots and compares ways to protect that view.

**Sources:** [Read requirements](replication-reliability.md#7-agreed-research-scope), [publication gaps](../reviews/commit-replication-review.md#cr2-blocker-for-fresh-reads-a-later-publication-can-hide-an-earlier-gap), [Raft state mapping](raft-state-mapping.md#1-state-from-figure-2).
