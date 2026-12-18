# pgElephant pgraft: Raft for an extension-owned store

**Reuse the persistence order and worker model.** The reviewed path replicates key/value commands. Its leader election does not establish PostgreSQL primary authority.
See [deployment](#1-deployment-and-authority), [write and read boundaries](#2-what-a-successful-write-means), [restart](#3-membership-and-restart) and the [partition test](#4-test-against-physical-wal).

Source review of `835bf392357d0c3f16633d4323ffac78800d8023` (18 December 2026). No build or failure test was run.

## 1. Deployment and authority

The [project overview](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L24-L38) advertises automatic failover and split-brain prevention. Its stated objects are a Raft log and key/value store.

| Component | Deployment in pgraft | Requirement for pgiraffe |
| --- | --- | --- |
| Process | Stock extension design. [PGXS](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/Makefile#L16-L21) builds the extension. A [shared-memory worker starts at consistent state](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L229-L247). | Reuse for voting on hot standbys. [Stock startup timing](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/bgworker.sgml#L118-L128) cannot supply decisions before consistency at this setting. |
| Election | The worker [loads](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L785-L793) a [Go shared library](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/Makefile#L84-L86). It uses embedded etcd Raft, not a separate etcd service. [PreVote and CheckQuorum are enabled](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1734-L1743). | Extension logic can elect a leader. Loss of contact takes time to detect. Require proof for each protected operation, even before step-down. |
| Data and fencing | Extension-owned log and store. The [worker handles JSON key/value commands](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_apply.c#L70-L84) and [rejects SQL entries outside a transaction](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_apply.c#L86-L116). Separate PostgreSQL fencing is unverified. | Count durable physical WAL on the selected history. Enforce SQL publication, fresh reads and the writer transition in core. |

**Sources:** Project and source links above; [agreed partition rules](../../architecture/replication-reliability.md#7-agreed-research-scope), [extension versus core](../../architecture/extension-feasibility.md#6-implementation-choice).

## 2. What a successful write means

**Durability.** The Go loop [retries persistence](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2222-L2253) before [sending messages](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2303-L2317).
It [encodes snapshots, entries and Raft hard state](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L801-L822) and [writes and synchronizes its file](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L780-L795).
This establishes local ordering. Raft supplies [committed entries separately](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2341-L2359). Neither step identifies a durable majority for a PostgreSQL commit record.

**Application.** For a nonempty normal entry, [Go advances its index when the queue accepts the entry](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2772-L2782):

```go
		if !enqueueForApply(entry) {
			return false
		}
		atomic.StoreUint64(&appliedIndex, entry.Index)
		notifyWaiter(dataWaiters, string(entry.Data))
```

**Client result.** The [C worker updates the store and marks the command](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_apply.c#L450-L503).
The SQL `kv_put` function [waits for the command status](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L61-L93).
It [returns true for applied and NULL for unknown](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L158-L167). Do not use the Go index alone as proof of local visibility.

**Reads.** [The getter](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L201-L210) [copies a local value under a lock](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv.c#L462-L499). This path does not establish current quorum authority.
For fresh SQL reads, confirm authority and local publication before taking the snapshot. Test client success separately from visibility to another transaction.

**Sources:** Go and C paths above; [transaction and read boundaries](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries).

## 3. Membership and restart

The [operator instructions](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L244-L254) specify one change at a time.
[Joining an existing group differs from bootstrap](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1747-L1760). The [configuration handler updates peer addresses and transport membership](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2817-L2831).
The project [recommends storage outside the database directory](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L143-L144).

The [Go snapshot pairs an index with configuration and data](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L3540-L3559). The [C worker saves and restores a key/value image](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L521-L550).
Reuse the pairing. For physical rejoin, verify a database image, retained WAL, entry term and voter set at the same boundary.
Keep local votes separate. A key/value restore cannot repair divergent PostgreSQL pages or authorize a timeline change.

**Sources:** Membership and snapshot paths above; [physical bootstrap](../../decisions/follower-bootstrap.md), [former-primary repair](../../decisions/former-primary-rejoin.md).

## 4. Test against physical WAL

**Proposed test.** Isolate A before its ordinary SQL commit reaches B or C. Let the pair elect a Raft leader.
Check A for client success, visibility in another session and stale primary reads before step-down.
Verify that B has the winning WAL before promotion. Restart A without the archive. Require repair before readmission.
The reviewed extension paths do not establish these results. Physical promotion, replay limits and point-in-time restore of the paired histories remain unverified.

Compare [Sawada's worker](masahiko-sawada-pg-raft.md), which starts only after recovery.
[BiHA's vendor documentation](biha.md#3-three-different-thresholds) separates election and write thresholds.
The [Neon source study](neon.md#1-wal-and-durability) follows physical WAL acknowledgements.
The [PolarDB source study](polardb.md#2-from-follower-disk-to-committed-wal) connects consensus indexes to WAL positions.
That connection is the missing evidence for using pgraft's quorum to protect ordinary database writes.

**Sources:** Comparative studies above; [safety contract](../../architecture/replication-reliability.md#7-agreed-research-scope), [replay and promotion](../../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin).
