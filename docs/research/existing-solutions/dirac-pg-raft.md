# dirac/pg-raft: Raft over PostgreSQL WAL operations

## 1. Decision

**Use this project as the reference for an independent Raft log that carries physical WAL.**
It shows how to commit a new term before PostgreSQL can generate a timeline or accept writes.
That makes it a useful control for [Q20](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).
It does not establish that the same sequence works with PostgreSQL WAL as the only log.

| Question | Finding |
| --- | --- |
| Can stock PostgreSQL participate? | [Yes, through FUSE](#2-deployment-and-wal-capture). The alternative uses a PostgreSQL 18.7 patch and a preloaded C library. Both use an external Raft process. |
| What does a majority store? | [Ledger entries and WAL bytes](#3-what-the-quorum-commits). By default the quorum need not wait for disk synchronization. |
| Can a transaction become visible too early? | [The answer depends on two settings](#4-where-a-transaction-waits). The extension wait does not cover all transaction settings. |
| Can a former primary skip rewind? | [Only under a stronger storage invariant](#5-can-a-wal-rebuild-replace-rewind). Returning from WAL flush before quorum breaks the argument. |
| What is the order of failover? | [Commit a term, catch up, promote, confirm the timeline, then advertise service](#6-election-promotion-and-read-authority). Standby flush and replay differ. |
| What survives compaction? | [A separate backup store matters](#7-backup-and-compaction). A log snapshot alone is not a runnable PostgreSQL data directory. |
| What should pgiraffe adopt? | Compare [published tests](#8-what-the-tests-establish) with the [Q1–Q20 assessment](#9-what-to-use-in-pgiraffe). |
| How does the cluster operate? | See the [four architecture questions](#10-four-architecture-questions) for WAL, client failover, bootstrap and membership. |

**Evidence.** This is a source review of `dirac/pg-raft` at `c7e4fd01ad32cf56181e77d43352d74adfb33aef`.
The [README describes the PostgreSQL 17 FUSE path](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L1-L15).
The [separate build targets PostgreSQL 18.7](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L23).
The upstream checks below use 18.7 at `f5c41f6681c910b3f69951bf6fb97c6d74605d25`, not the [pgiraffe 18.0 baseline](../../architecture/extension-feasibility.md).
Test results belong to the project. This review did not run its code.

**Sources:** Project overview and build above; [pgiraffe requirements](../../architecture/replication-reliability.md#7-agreed-research-scope).

## 2. Deployment and WAL capture

Each server has a PostgreSQL instance and a separate Raft node. The [node controls PostgreSQL](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/notes.md#L39-L52).
The [configuration parser](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.cc#L37-L54) separates three decisions:

1. `wal_capture` selects where to intercept bytes: `fuse` or `hook`.
2. `commit_wait` selects where to wait for Raft: `fsync` or `sync_rep`.
3. `leader_sync` and `follower_sync` select which ledger writes require disk synchronization before they count.

The [defaults](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) are `fuse`, `fsync`, `false` and `false`.
In particular, the name `fsync` identifies a wait location. It does not specify the durability of a vote or ledger entry.

**FUSE path.** The [node mounts a filesystem over `pg_wal`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L768-L790).
The [segment handler examines writes and publishes ranges](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L159-L188).
The [FUSE `flush` operation does not enforce agreement](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L107-L124).
The `fsync` operation [waits for the tracker after releasing the segment mutex](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L190-L226).
The PostgreSQL backend can still hold its own WAL lock. Check the effective sync method:
[explicit configuration can override the default `fdatasync`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L116).

**Hook path.** The node [preloads `pg_raft_wal` and sets its socket and wait mode](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L446-L456).
The [library registers three hooks unconditionally and a fourth for `sync_rep`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L280-L284).
These are additions to PostgreSQL, not stock extension interfaces.

| New interface | Where the patch calls it | Consequence |
| --- | --- | --- |
| `wal_write_hook` | [After writing a WAL range](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L60-L93) | The extension receives the newly valid bytes, not the unused tail of a partial page. |
| `wal_flush_hook` | [At segment completion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L94-L105) and [at a requested flush](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L106-L136) | A successful hook can replace the local file sync. PostgreSQL then relies on the external durability contract. |
| `wal_timeline_hook` | [After the durable rename of the history file](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L15-L27) | It reports an installed history. It cannot reserve the timeline before the fork. |
| `sync_rep_wait_hook` | [Inside `SyncRepWaitForLSN`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L150-L164) | It can replace the normal standby wait only when PostgreSQL requests synchronous replication. |

**What crosses the socket?** The [C callback ignores the data pointer and sends the range](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L196).
The [node handles write, flush and commit as different requests](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L55-L94).
The tracker [can keep bytes pending](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L125).
Receiving a write reply therefore does not prove that the bytes reached another node.

**Cost of the early wait.** [Upstream `XLogWrite` requires `WALWriteLock` and a critical section](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2298-L2317).
The [patch contract](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L174-L187) rules out ordinary error recovery there.
A delayed quorum can therefore block other WAL writers. Grouping transactions in a flush can amortize the wait.
Moving the wait out of the lock changes the [page safety argument](#5-can-a-wal-rebuild-replace-rewind), not just performance.
Both hook modes still perform external I/O while holding the lock.
The [receive loop retries interruptions](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L87-L98).
Test a node that accepts the request and then stalls, separately from a closed socket.

**Sources:** Configuration, node, preload and hook patch above; [PostgreSQL extension boundary](../../architecture/extension-feasibility.md#2-extension-components).

## 3. What the quorum commits

An [entry](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/entry.h#L7-L19) carries a term and a command.
The [command variants](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L74-L87) include a tick with no WAL bytes.
[Write and flush operations describe byte ranges](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L28-L56).
The [default pending threshold is 64 KiB](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L61-L65).
One operation can cover several records. A flush can also be empty. A ledger index is not a PostgreSQL record-end LSN.

**Consequence for Q2 and Q5.** The design can order an election marker even when PostgreSQL has produced no new bytes.
It does not prove that equal `(term, end LSN)` pairs identify equal prefixes in the [native-WAL proposal](../../architecture/raft-state-mapping.md#2-log-entries-and-terms).
It also differs from a position-only log: the replicated operations carry the WAL payload.

### Log matching and votes

The [ledger encoder stores an index, term, checksums and payload](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L313-L340).
The [append path assigns the next integer index](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L925-L945).
The [follower verifies the predecessor above the compacted base, checks the chain and replaces a conflicting suffix](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L979-L1022).
The base must already represent the correct history. A checksum cannot select that history.

The [pre-vote checks recent leader contact and log freshness](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1134-L1148).
A [candidate checks `needs_backup` and records its self-vote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L562-L588).
A [voter checks the candidate's log](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L708-L754) by
[last term and index](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1257-L1261).
A [separate term file records the vote before success](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1932-L1964).
Its [replacement protocol synchronizes the file and parent unless `no_sync` is set](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1850-L1869).
This is separate from the two ledger settings.

The [same configured server count initializes vote and match tracking](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L30-L38).
The [tally indexes votes by node ID](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/vote_tally.cc#L6-L29).
Treat this as a fixed group. Editing ABC to ABD on different nodes can make AC and BD disjoint majorities.
Use [joint majorities](consensus-comparison.md#membership-and-joint-consensus) as a separate test.

### When a copy counts

The [node combines configuration and runtime flags](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L220-L222).
The [server passes `leader_sync` to the ledger](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L21-L29).
The [ledger advances its reported durable position immediately when synchronization is off](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L901-L903):

```cpp
  if (options_.no_sync || !options_.sync) {
    durable_.store(last_locked());
  } else if (dsync) {
```

In that mode [background synchronization runs separately](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1178-L1197).
With `follower_sync`, a [follower checks synchronization through the matched end before replying](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L931-L953).
The [quorum calculation considers all match indexes](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.cc#L3-L24).
It does not require the leader to be one of the counted copies.

| Enabled disk waits | Possible majority in ABC with A leading | What that majority establishes |
| --- | --- | --- |
| Neither | A and B | Both copies can still be in the operating system cache. |
| Leader only | B and C | Neither follower must wait for disk. |
| Followers only | A and B | Only B must wait for disk. |
| Both on every node, `no_sync` disabled | Any pair | Both paths require synchronization. Restart and storage behavior still need verification. |

**Derived failure schedule.** Delay C. Let A and B count X from cache and acknowledge the client.
Isolate A. Power-cycle B before synchronization. Suppose B loses X and recovers its earlier prefix.
B and C can now elect a leader without X. A's surviving copy cannot constrain that majority.
This tests the [comment about simultaneous power loss](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L55) with one cache loss and a partition.
It assumes successful restart with a shorter log. It is not a reported loss.

**Even with disk waits enabled**, [reopen initializes `synced_` from the last readable entry](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L538-L545).
Kill the process before sync, restart with the host cache intact, then remove power after the next acknowledgement.
Verify that an earlier cached entry cannot count as stable merely because the new process could read it.

**Sources:** Ledger, voting and match paths above; [pgiraffe storage and retention](../../architecture/extension-feasibility.md#3-persistent-state-and-wal-recycling).

## 4. Where a transaction waits

The node [constructs the tracker with `!sync_rep_`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L246-L247).
The table assumes leader mode. The [tracker rejects fenced flushes but completes follower flushes immediately](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L155).
PostgreSQL must never accept ordinary writes in the latter state.
In `fsync` mode, the [completion callback waits for the Raft result](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L190-L205).
In `sync_rep` mode, [the flush can complete after local submission](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L169-L188).

| Capture | `commit_wait = "fsync"` | `commit_wait = "sync_rep"` |
| --- | --- | --- |
| FUSE | The intercepted flush waits for Raft. | The node acts as a [synchronous standby](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L722-L733). The stock wait can end on [cancellation](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L311-L325). |
| Hooks | The flush hook waits before a normal synchronous commit sets local status. | The [extension waits for the target LSN or raises `PANIC`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L198-L212). It ignores the `commit` argument. |

**The hook is conditional.** The [patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L157-L159) adds:

```diff
+	if (sync_rep_wait_hook && SyncRepRequested() &&
+		sync_rep_wait_hook(lsn, commit))
+		return;
```

In [upstream 18.7](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/replication/syncrep.h#L18-L19):

```c
#define SyncRepRequested() \
	(max_wal_senders > 0 && synchronous_commit > SYNCHRONOUS_COMMIT_LOCAL_FLUSH)
```

**`remote_apply` needs a separate contract.** The [node gives `SyncAcker` the applied ledger's byte end](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L478).
The [acknowledger reports one position for write, flush and apply](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L218-L243).
It uses the smaller of the committed and received positions. The hook [also waits on ledger progress](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L56-L69).
Neither result measures SQL replay on a PostgreSQL standby. A read routed to B after success still needs its own visibility check.

The [project defaults to `synchronous_commit=on`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L93).
PostgreSQL [lets a session change it](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/misc/guc_tables.c#L5207-L5215).
For an ordinary WAL-logged insert with an XID, compare these paths:

- `on`: PostgreSQL [flushes before setting local status](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1519).
  The [later wait still holds locks and keeps the XID active](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1559-L1567).
  [Removal from the active array follows](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2397-L2405).
- `local`: PostgreSQL still requests a flush but skips the synchronous replication hook.
  The early barrier still applies in `fsync` mode. In `sync_rep` mode neither step requires quorum before success.
- `off`: absent a forced flush, [asynchronous commit records status without waiting for that flush](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1524-L1542).
  Neither wait location guarantees quorum for this transaction. A concurrent flush may cover it, but need not do so.

The project [acknowledges the setting gap](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/todo.md#L121-L129).
**Derived test:** delay peer acknowledgements, then commit with each setting. Record client success, visibility in another session and logical output separately.
Do not treat a final commit result as the only observation.

**Two-phase commit.** PostgreSQL also invokes the wait for [prepare](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1247-L1256),
[commit prepared](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2395-L2411) and
[rollback prepared](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2483-L2499).
The shared call site is useful. It does not prove that a concurrent resolver, restart or status query can never observe an uncertified outcome.
Test all three transitions with independent sessions and a crash at each boundary.

**Sources:** Tracker, hook and upstream paths above; [pgiraffe publication controls](../../reviews/commit-replication-recheck.md#1-disposition-of-cr1cr8).

## 5. Can a WAL rebuild replace rewind?

The [project's argument](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/notes.md#L58-L62) requires **every relevant page flush to depend on committed WAL**.
The distinction is between the WAL describing the page and the later transaction decision.
A page can legitimately contain an uncommitted transaction if the winning history retains the WAL that describes that page.

PostgreSQL [calls `XLogFlush` before writing a permanent buffer](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4353-L4379).
It can [return immediately for an already flushed position](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2794-L2799).
In `fsync` mode, a durable quorum behind that position would protect the logged page change on this path.
That is a useful candidate for [Q14](../../open-questions.md#q14), not a proof for all file operations.

**Counterexample to the argument in `sync_rep` mode, not a reproduced failure:**

1. Isolate A before B or C stores the WAL for a new heap page change. Keep A running long enough for a flush.
2. Let the tracker return after local submission. PostgreSQL can now consider that WAL flushed.
3. Evict the dirty page while the transaction is open or its commit is waiting. The buffer writer does not wait for SQL publication.
4. Let B and C select a history without that change. Replace only A's WAL. What restores the earlier page?

The [restart path disables automatic crash restart](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L439-L445).
It [rebuilds WAL after an unclean run](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L289-L297).
That addresses a rejected WAL tail. It cannot, by itself, undo a persisted data page.
Check the page bytes and page LSN after rejoin, including an index split and a checkpoint.
Keep [fenced rewind or rebuild](../../decisions/former-primary-rejoin.md) until these cases and lost ledger durability are resolved.

**Sources:** Project restart paths above; [PostgreSQL page persistence](../postgresql-internals/speculative-pages.md), [stock crash experiment](../../reviews/commit-replication-recheck.md#physical-residue-after-crash).

## 6. Election, promotion and read authority

**The important Q20 difference is where the first entry lives.** The [winner appends an empty command in its new term](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L613-L638).
The [commit calculation rejects an older-term target](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1210-L1222).
On a successful append reply, the [candidate reports leadership when commitment reaches the log tip](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L995-L1017).
This separates winning votes from asking PostgreSQL to promote.

Suppose A fails after A and B store X in term 7. B wins term 8 with C.
B can replicate X and an empty ledger entry to C before its PostgreSQL instance accepts WAL insertion.
The term-8 entry establishes the prefix through X without a client write. If X already committed, the new quorum establishes knowledge of it.
In pgiraffe, a native `TERM_START` record needs a PostgreSQL writer. This is the [pre-fork certification alternative](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal), not a solution with native WAL alone.

**Check the gap between commitment and application.** The [observer contract](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.h#L49-L52) promises both.
The [local sync callback can advance a candidate's match](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L273-L280).
The [commit index changes before application acquires its lock](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1217-L1229).
Pause the callback there. Deliver another successful append reply. Check whether the leadership notification can precede application of the inherited tip.
The notification condition checks the commit index. This is a proposed ordering test, not evidence of an incorrect SQL result.

**Three progress measures.** [Ledger application materializes WAL, updates state and notifies the node](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1239-L1253).
The [state machine tracks `log_idx`, `flushed_lsn` and `wal_end` separately](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_state.h#L46-L66).
The [ordinary sender limit is `flushed_lsn`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485).
Promotion instead targets `wal_end`, the greatest applied byte end. The [project allows an incomplete record at that end](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/raft.md#L91-L93).
Check a partial final record and a receiver reconnect during catch-up.

**Flush is not replay.** The [promotion loop waits for `standby_flushed_`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L642-L662).
The [upstream receiver reports separate flush and replay positions](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1214-L1223).
PostgreSQL [continues replay of streamed WAL after the trigger](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L4009-L4021)
and [can finish archive and local WAL](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3667-L3679).
The loop alone proves neither premature promotion nor replay to an exact authorized endpoint.
Test both a blocked redo operation and an extra local segment.

The node [installs known history, changes tracker mode and requests promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L664-L687).
It [rejects timeline reuse and waits for the new history to commit](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L689-L712).
The [post-promotion checkpoint failure only produces a warning](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L714-L720).
The [remaining steps can still mark the node as serving](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L722-L740).
Test a second failure between history installation, certification, checkpoint and client admission.

**Fencing and reads.** On [loss of leadership](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L515), the node fences the tracker, detaches the acknowledger and requests PostgreSQL termination.
The [kill routine sends signals](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L254-L265).
A suspended supervisor cannot execute this callback until it resumes.
Test a live SQL connection to A while the supervisor is paused and B and C elect a replacement.

The [proxy manual](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L125-L135) describes a fresh status request when cached state exceeds one heartbeat.
The [tracker checks every 100 ms for exactly one serving node](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L77-L120).
The [Asio routing path](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L329) uses the [cached selection](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L43-L46).
The documented age check is not apparent there. The proxy [closes old primary connections on a change](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457).
Even a fresh routing decision would not confirm authority for a later statement on the same connection.
For pgiraffe, require a [request-bound read check](../../architecture/follower-reads.md#5-which-read-contract-fits-postgresql) before selecting a fresh snapshot.

**Sources:** Raft observer, node, receiver, supervisor and proxy paths above; [promotion requirements](../../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin).

## 7. Backup and compaction

**The system installs two different objects.** A Raft snapshot restores replication state. A PostgreSQL backup supplies the data files.
Finishing one operation cannot authorize SQL or prove that a node may resume voting under its old identity.

1. **Select a donor.** A [standby checks local eligibility](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1002).
   [Staggered time and WAL thresholds plus leases](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L66-L93) reduce duplicate work.
   The donor runs [`pg_basebackup --checkpoint=fast -X stream`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L349-L367)
   and [checks the scratch image](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L401-L431).
2. **Publish and select an image.** The [directory store stages, synchronizes and renames a copy](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L129-L155).
   Selection [takes the last item](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L57-L64) in a [sorted listing](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L204-L220).
   [Timeline sorts before LSN](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.h#L17-L33). Numeric order cannot prove common ancestry.
3. **Retain WAL.** The [retention update](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L570-L575) uses the [segment containing the backup end](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L95-L100).
   [Application and checkpoint progress constrain compaction](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1368).
   If B1 replaces B0 and compaction removes intervening WAL, B0 may no longer reach current history.
   The project [lists corruption of the newest backup as a risk](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/backup.md#L311-L316).
4. **Install the ledger.** The [receiver records a pending installation and sets `needs_backup`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L828-L867).
   [Reopen resolves the staged file](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L536).
5. **Install the database.** The [node retrieves the selected backup and moves WAL files](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L426).
   The [restore path empties the destination before copying](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L460).
   The [completion check uses a numeric segment bound before clearing `needs_backup`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L293-L309).
   [PostgreSQL starts later](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L531-L565).
   Interrupt the install on both sides of that flag change. Check stable storage, matching history and every tablespace before admitting the copy.

**A rebuilt voter is not a new identity.** A [missing term file yields default state](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1898-L1905).
A [peer response can advance the term before the vote collection finishes](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L690-L705).
A [higher term clears the previous vote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1932-L1941).
[Startup enables voting for a positive term](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L86).
Test a voter that voted in term T, lost its files, learned T again and crashed before recording a new vote.
Check whether it can now vote for a different candidate in T. This assumes loss of stable state and identity reuse, not an ordinary restart.

**Proposal for Q15.** Reuse the standby donor and shared image. Preserve local voting promises independently.
Keep two verified images and enough WAL to recover from the older image if fallback is required.
Treat a historical restore as isolated until a separate admission check succeeds.
The [standalone restore test](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_backup_test.cc#L97-L122) does not establish point-in-time recovery to a selected target.

**Sources:** Donor, store, ledger and restore code above; [pgiraffe bootstrap](../../decisions/follower-bootstrap.md), [voting evidence after rebuild](../../reviews/commit-replication-recheck.md#q17-g-rebuild-must-preserve-election-evidence).

## 8. What the tests establish

### Throughput with disk synchronization

The [23 November 2026 campaign](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L803-L821) used binaries from `667816b`, not the revision reviewed here.
Three EC2 `i4i.8xlarge` hosts ran PostgreSQL 18.7 in separate zones with local NVMe storage.
A fourth zone hosted `pgbench`. The client connected directly to the primary. The reported round trip was about 0.58 ms.
The workload used the TPC-B-like script, simple queries, at most 30 threads, 30 seconds of warm-up and 120 seconds of measurement.
The primary did not change.

The [baseline required `ANY 1 (s1, s2)`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L823-L843).
The [scale 1000 setup](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L1003-L1009) used LZ4, `max_wal_size=64GB` and both ledger syncs.
All used `synchronous_commit=on`, checksums and full-page writes. WAL recycling and zero initialization differed.
Each of [five rounds](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L1056-L1070) ran the setups in the same order.
Each setup used a fresh cluster, then reused the tables as the client count increased.

The 15 throughput means below match recalculation from the [75 published rows](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L1108-L1184).
The [last two columns](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L1190-L1206) show mean transaction and commit-statement latency at 300 clients.

| Setup | 150 clients, TPS | 200 clients, TPS | 300 clients, TPS | Transaction, ms | `END`, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| PostgreSQL synchronous replication | 32,247 | 41,331 | 50,519 | 5.925 | 1.688 |
| Hook, `fsync` | 29,401 | 38,088 | 49,190 | 6.083 | 1.993 |
| Hook, `sync_rep` | 30,321 | 38,996 | 47,217 | 6.341 | 1.973 |
| FUSE, `fsync` | 29,594 | 38,425 | 49,136 | 6.095 | 2.000 |
| FUSE, `sync_rep` | 29,887 | 38,625 | 46,930 | 6.378 | 2.043 |

**Interpretation.** At 300 clients both early waits reached about 97% of baseline throughput.
The hook's mean `END` still took about 18% longer than the baseline. Throughput and latency answer different questions.
Overlapping rounds helped at 150 and 200 clients but lost throughput at 300.
The [scale 100 results](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L852-L865) differ with other settings also changed.
The [campaign logs and drivers are outside the repository](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/bench/README.md#L845-L850).
These measurements do not establish a general performance advantage for either capture method.

### Failure tests and time to service

The [two-hour fault campaign](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/README.md#L108-L121) used three local nodes on macOS, FUSE and the early wait.
The [template disables both ledger syncs](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/config.toml.in#L15-L23).
The project reports 97 actions, 20 successful checks, 240,229 acknowledged writer IDs and 98 unknown outcomes.
The [primary check looks for missing acknowledged IDs and compares aggregate balances](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/chaos.py#L324-L367).
It allows extra IDs. Equal balances alone would not detect every lost `pgbench` transaction.
Periodic checks cannot rule out transient visibility. Process crashes on one host do not remove its page cache.
The [project distinguishes pauses from network partitions](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/README.md#L203-L206).

For [39 unplanned leader failures](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/README.md#L125-L134), the clocks started at the fault:

| Event | Median, s | p90, s | Maximum, s |
| --- | ---: | ---: | ---: |
| Election | 0.29 | 0.40 | 0.48 |
| Node reports serving | 1.38 | 1.64 | 3.98 |
| Proxy reports a primary | 1.51 | 1.85 | 4.18 |

The [analysis uses proxy observations](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/election_times.py#L83-L103).
The [separate recovery probe executes `SELECT 1`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/chaos.py#L305-L316).
**None measures the first successful protected write.**
[Fault 35 left the cluster without a serving primary for 89 seconds after quorum returned](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/README.md#L178-L184).
[Fault 94 exposed a primary seven seconds before it could commit](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/chaos/README.md#L185-L189).
These are historical observations. The [earlier timeline mismatch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/todo.md#L8-L17) also needs a repeat after ledger changes.

**Integration tests.** The [handover test](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_test.cc#L153-L188) checks timeline, row count and replay.
The [wiped-node test](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_recovery_test.cc#L123-L146) checks catch-up and `needs_backup`.
The [restart test plants a segment and marker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_restart_test.cc#L138-L157).
These assertions are useful controls. They do not simulate a torn database installation or establish protection against early publication.
Record skipped tests: [the node test can return early when PostgreSQL is unavailable](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_test.cc#L70-L78).

**Sources:** Published benchmark rows, fault report, measurement scripts and integration tests linked above.

## 9. What to use in pgiraffe

**Keep the native-WAL proposal and model the independent ledger as a control.**
The ledger can certify a suffix before the timeline fork. It also introduces another persisted history, a second installation protocol and extra WAL copies.
The [benchmark](#8-what-the-tests-establish) does not compare this cost with a native-WAL implementation.
For each [research question](../../open-questions.md), the following table gives a proposal, not a change to an accepted decision.

| Question | Evidence and consequence |
| --- | --- |
| Q1: headers | [Byte-range capture](#2-deployment-and-wal-capture) can preserve WAL headers. The hook patch changes server interfaces instead. |
| Q2: index | [Integer ledger indexes](#3-what-the-quorum-commits) can advance without WAL. Keep them as a control for record-end LSNs. |
| Q3: terms | [An election precedes the fork](#6-election-promotion-and-read-authority). Keep the voting term independent of the timeline. |
| Q4: storage | [Separate the local vote file](#log-matching-and-votes) from replaceable database images and replicated entries. |
| Q5: entries | [Operations can batch or split records](#3-what-the-quorum-commits). Compare against one complete record per entry with transport batching. |
| Q6: term start | [Commit a current-term entry](#6-election-promotion-and-read-authority) before SQL readiness. A local append alone cannot certify X. |
| Q7: resource manager | [Four hooks](#2-deployment-and-wal-capture) capture or wait for existing WAL. A custom resource manager only interprets its own records. |
| Q8: term map | Test [reopen after a process crash](#when-a-copy-counts). Rebuilding a lookup map does not prove that the tail reached disk. |
| Q9: checkpoint | [Bind retained WAL to a recoverable image](#7-backup-and-compaction) and preserve both voter sets during a joint change. |
| Q10: matching | A [ledger checksum chain](#log-matching-and-votes) checks different evidence from a term and an LSN. Keep the prefix proof open. |
| Q11: rejoin | [Rebuilding `pg_wal`](#5-can-a-wal-rebuild-replace-rewind) cannot remove rejected page contents. Preserve rewind evidence first. |
| Q12: admission | Measure [lock stalls](#2-deployment-and-wal-capture), pending bytes and outstanding commits independently. A batch threshold does not bound total divergence. |
| Q13: repair cost | Compare WAL reconstruction, rewind and full restore only for eligible histories. [Proxy recovery times](#8-what-the-tests-establish) measure none of these. |
| Q14: page persistence | [Force agreement at flush](#5-can-a-wal-rebuild-replace-rewind) as the strong control. Repeat under buffer pressure and loss of quorum. |
| Q15: bootstrap | Reuse [standby backups](#7-backup-and-compaction). Interrupt each installation stage and corrupt the newest image. |
| Q16: replay policy | [Committed ledger bytes](#6-election-promotion-and-read-authority) offer a baseline. Check complete records and all recovery inputs separately. |
| Q17: follower snapshots | [Proxy routing](#6-election-promotion-and-read-authority) cannot protect a speculative SQL view. The project does not establish a safe XID exclusion policy. |
| Q18: publication | A [quorum wait](#4-where-a-transaction-waits) is not an ordering rule for backend publication. Pause X after agreement and let Y finish first. |
| Q19: DDL | [Receiver flush can lead replay](#6-election-promotion-and-read-authority). Hold a conflicting lock across two statements and require bounded release or a retry. |
| Q20: promotion | [Certify the inherited suffix before promotion](#6-election-promotion-and-read-authority) in the independent-log model. Compare with fenced recovery in the native-only model. |

### Comparison with the three physical replication references

| Reference | Difference from dirac/pg-raft | Decision for pgiraffe |
| --- | --- | --- |
| [BiHA vendor documentation](biha.md#3-three-different-thresholds) | BiHA separates election, write availability and synchronous replication thresholds. Dirac applies Raft to WAL operations. | Count durable copies for the actual entry. Neither an election nor permission to accept writes suffices. |
| [Neon source](neon.md#1-wal-and-durability) | Safekeepers vote on WAL history outside compute. Dirac also retains ordinary local PostgreSQL data files. | Reuse the distinction between term history and flush progress. Add [local page repair](neon.md#7-what-changes-with-local-postgresql-data-files). |
| [PolarDB source](polardb.md#3-sql-visibility-and-page-writes) | PolarDB checks consensus in server paths for commit and page writes. Dirac can move the wait between WAL flush and transaction completion. | Check page durability independently if commit waits move outside `WALWriteLock`. |

### First experiment to model

Model A, B and C with the archive offline. Give A and B an acknowledged X. Fail A before B learns the decision.
Require B and C to recover without a new client write. Compare a separate term entry against a native term record.
Crash B after each transition. Repeat with a partial last record, a rejected page change and an unavailable backup.
Require the surviving majority to retain X. Require a superseded leader to refuse fresh reads and new commits.
Measure election, history certification, replay, SQL readiness, first successful protected write and repair separately.

**Recommendation.** Keep [protocol decisions in the extension and enforcement in PostgreSQL](../../architecture/extension-feasibility.md#6-implementation-choice).
Do not treat the four hooks as a minimum patch. They leave settings, read authority, restart and pre-fork validation unresolved for pgiraffe.
If the native design cannot make progress safely, compare an independent certificate for the exact elected tip before duplicating all WAL bytes.

**Sources:** [Agreed research scope](../../architecture/replication-reliability.md#7-agreed-research-scope), [native-WAL mapping](../../architecture/raft-state-mapping.md), [open publication and promotion cases](../../architecture/publication-and-promotion.md), and the source studies above.

## 10. Four architecture questions

1. **Raft log and PostgreSQL WAL.** The log head is the last ledger entry. A ledger entry can carry WAL bytes, timeline history or a term marker.
   The leader [advances `commit_idx` after majority match for a current-term entry](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1222).
   The follower [caps it at the matched end](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L931-L953).
   Application [writes WAL before advancing the applied index and notifying the sender](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1253).
   The [sender normally serves through the applied `flushed_lsn`](#6-election-promotion-and-read-authority); PostgreSQL receives, flushes and replays that WAL separately.
   On the primary, [`fsync` mode gates intercepted WAL flush; `sync_rep` gates the configured synchronous COMMIT wait](#4-where-a-transaction-waits).
   Settings can bypass the wait, and [ledger synchronization settings](#when-a-copy-counts) determine whether a counted copy reached disk.
   The [ledger can replace a conflicting suffix](#log-matching-and-votes), and restart can rebuild WAL from the committed prefix.
   If the rejected suffix reached a data page, [WAL replacement does not repair it](#5-can-a-wal-rebuild-replace-rewind).

2. **Client operation after primary change.** The client uses the [fixed primary port](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L8-L16).
   After [promotion and timeline confirmation](#6-election-promotion-and-read-authority), the [proxy tracker checks every 100 ms for exactly one serving node](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L77-L120).
   Losing the primary's status connection can clear the selection. The Asio path [waits up to the failover deadline for new primary-port connections](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L329).
   A [selection change closes old primary-port bridges, even if there is no replacement yet](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457).
   [Per-node ports stay pinned](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L99-L109).
   The [source](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L125-L165) shows a byte relay. It cannot move an open transaction or session state.
   The client or its pool reconnects and recreates session state.
   PostgreSQL [aborts a still-open transaction when its backend ends](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/protocol.sgml#L1553-L1572).
   A lost COMMIT reply leaves the result unknown.
   Use the [client retry contract](postgresql-synchronous-replication.md#client-retry-contract) to check the outcome before replaying the operation.

3. **Initial state and catch-up.** The [bootstrap command makes and verifies a base backup from scratch PostgreSQL](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L80-L101).
   Later, a [standby publishes a streamed base backup to the shared store](#7-backup-and-compaction).
   Restore uses the latest image, with the [timeline and end LSN from the backup manifest](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L16-L42).
   PostgreSQL [starts redo from the image's redo point using its bundled WAL](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L406-L425).
   The [retained WAL overlaps the segment with the backup end](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/backup.md#L228-L242).
   An out-of-date ledger installs a [Raft snapshot that resets progress to the header state and sets `needs_backup`](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L828-L867).
   [Ledger reopen completes an interrupted install](#7-backup-and-compaction). The ledger then receives the tail by AppendEntries. PostgreSQL streams through its local sender.
   A [backup older than the snapshot's first segment delays restore](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L531-L549).
   The [segment check](#7-backup-and-compaction) does not verify each intervening segment, common timeline ancestry or recovery from a torn restore.
   The [backup documentation](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/backup.md#L311-L316) warns that older images can lack required WAL.

4. **Live membership.** The [configured `servers` count fixes the vote and match sets](#log-matching-and-votes).
   The [project documents that joining outside that list is unsupported](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/node.md#L465-L472).
   A fixed member can acquire voting eligibility from a [positive stored term](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L75-L84) or from [peer term responses that satisfy the startup vote count](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L690-L705).
   `needs_backup` [blocks candidacy](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L562-L571), but the [vote-grant path checks term, eligibility, log and prior vote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L708-L754) without checking that flag.
   Restoring data gives no new voting rights. The [command set](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L74-L87) has no live change entry.
   There is no committed voting-rights transition or recovery protocol for a partial configuration change.
   An unavailable member still counts in the majority denominator. A leadership change within the fixed group does not remove the former leader.

**Sources:** Linked ledger, proxy, bootstrap and restore paths above; [backup retention](#7-backup-and-compaction) and [election and promotion](#6-election-promotion-and-read-authority).
