# pgElephant pgraft: Raft for an extension-owned store

**Reuse the persistence order and worker model.** The reviewed path replicates key/value commands. Its leader election does not establish PostgreSQL primary authority.
See [deployment](#1-deployment-and-authority), [write and read boundaries](#2-what-a-successful-write-means), [restart](#3-membership-and-restart) and the [partition test](#4-test-against-physical-wal).
See the [four architecture questions](#5-four-architecture-questions) for client operation, catch-up and live membership.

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

## 5. Four architecture questions

1. **Raft log and PostgreSQL WAL.** Raft agrees on extension commands and configuration entries. The extension log head is the last Raft entry; it has no WAL LSN.
   The Ready loop [persists entries and hard state, then records `HardState.Commit`](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2287-L2317).
   [Only committed entries reach the apply path](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2339-L2359).
   The [Go `appliedIndex` tracks queue acceptance for data entries](#2-what-a-successful-write-means).
   Actual application occurs when the C worker changes its local store and records the result. That is separate from PostgreSQL redo.
   The [etcd Raft log can replace conflicting uncommitted entries](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/log.go#L105-L139); the worker has no earlier speculative store change to undo on this path.
   The [documented replication scope](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L370-L378) excludes SQL and DDL.
   This protocol does not gate native WAL delivery, replay, flush or SQL COMMIT. It supplies no repair for a rejected PostgreSQL suffix.

2. **Client operation after primary change.** The app or operator can query [`pgraft.get_leader()` and `pgraft.is_leader()`](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L219-L239) and connect to the reported node.
   [Raft detects loss of quorum](#1-deployment-and-authority). The election moves the extension role only.
   The [client URL settings open no listener](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L93-L97); the client selects its SQL endpoint.
   A connection to a surviving PostgreSQL server can stay open; a connection to a failed server must be replaced.
   The extension does not move an open transaction or session state. New leader-only calls must go to the new Raft leader.
   For an ordinary lost SQL COMMIT reply, use the [client retry contract](postgresql-synchronous-replication.md#client-retry-contract).
   Separately, a [key/value timeout returns an unknown result and gives a command ID](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L61-L93).
   The [documented status check needs that ID](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L109-L117). A lost connection can also lose the ID.
   A retry [generates a new ID](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_kv_sql.c#L40-L62), so that status mechanism is not cross-leader deduplication.
   Check the operation result before retrying. Repeating a put after an intervening write can overwrite that newer value.

3. **Initial state and catch-up.** An operator supplies running PostgreSQL. An empty extension instance [starts in `existing` mode with no Raft configuration](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1747-L1764).
   The leader [sends entries from the peer's next index or a snapshot if that range is gone](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L616-L659).
   The [worker snapshot request follows all entries through its index](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L3521-L3535).
   The [snapshot binds the store image to that Raft index and voter configuration](#3-membership-and-restart).
   etcd Raft [rejects a snapshot if the recipient is absent from its configuration](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L1874-L1903).
   Inference: if compaction removed the required prefix and the latest snapshot predates admission, the joiner needs a newer snapshot.
   The receiver [queues the restore before committed entries above the snapshot index](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2322-L2355).
   The [C worker retries an invalid image](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft.c#L521-L536) rather than skipping the missing state.
   This ordering covers the key/value image and Raft tail. It provides no PostgreSQL base backup or PostgreSQL recovery LSN.
   The [operator guide warns that `pg_basebackup` can copy a peer's Raft identity](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L39-L52).

4. **Live membership.** The documented SQL path [adds or removes one member at a time through the leader](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L242-L259).
   [`add_node` proposes `ConfChangeAddNode`](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1879-L1900).
   [`remove_node` keeps the member's transport until apply](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1934-L1951).
   The [pinned etcd Raft dependency](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/go.mod#L1-L5) [commits the change under the old majority](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/README.md#L191-L197).
   Each node [applies the committed entry to its local voter set and then updates transport membership](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L2817-L2831).
   That apply step changes the quorum at the leader, even before the joining node installs its store image.
   The joiner learns its local membership from the change entry or [snapshot configuration](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L1917-L1938).
   etcd Raft [requires local voter membership and no pending Raft snapshot to campaign](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L1940-L1945).
   There is no learner phase, PostgreSQL replay check or SQL readiness gate before voting membership changes.
   A three-to-four voter addition raises the majority from two to three; a lagging new voter can therefore reduce availability.
   An unavailable voter can be removed only while an old majority can commit the removal. A two-voter group with one unavailable voter cannot do so.
   If a change loses its reply, the [SQL wait allows for late completion](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_sql.c#L398-L419).
   Check the new leader's configuration before proceeding. A change that did not commit can be replaced.
   The SQL path [does not exclude the current leader as the removal target](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_sql.c#L477-L499).
   The library [blocks proposals when the local member is removed](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/node.go#L400-L428).
   Immediate step-down is [conditional in the library](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L1983-L2002), and pgraft [does not set that option](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1729-L1743).
   The [project test removes a follower and checks catch-up after re-addition](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/test/cluster/run.sh#L293-L314).
   That test does not establish a bounded handover on leader removal.

   **Restart after a committed change.** pgraft [loads peer addresses separately from the voter set](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1622-L1645).
   Its [embedded `MemoryStorage`](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L163-L174) [returns the snapshot's voter set](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/storage.go#L120-L124).
   pgraft [reads the key/value apply index](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1648-L1655), [caps it at the committed index](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1687-L1691), and [resets it if the stored voter set is empty](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1693-L1705).
   It [passes that index as `Applied`](https://github.com/pgelephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/src/pgraft_go.go#L1726-L1735). etcd Raft [restores the snapshot configuration and sets the apply position](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/raft.go#L469-L484).
   Raft then [delivers entries only above that position](https://github.com/etcd-io/raft/blob/f35a02212416d045c574e30aa59d4b07c4b8d732/log.go#L218-L239).
   Inference: if a nonempty snapshot predates a committed membership change, later key/value writes can move `Applied` past that change.
   Restart can then skip the change and start with the older voter set, even with the committed entry still on disk.
   This is a source-derived restart case. Recovery of the current voter set in a running cluster remains unverified.

**Sources:** Linked pgraft SQL, Go, and test paths above; etcd Raft v3.6.0 membership and log paths.
