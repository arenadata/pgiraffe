# PostgreSQL replication: nine approaches

English | [Русский](approach-comparison.ru.md) | [Method](comparison-methodology.md)

**Three of nine systems use agreement to select the database WAL history.** Four use native physical replication with separate promotion rules. Two extensions do not replicate ordinary tables. These groups describe mechanisms, not reliability scores.

| [Question](analysis-questions.md) | Main distinction |
|---|---|
| [1. Commit and replay](#1-commit-and-replay) | A remote wait can delay a reply without stopping redo. |
| [2. Client failover](#2-client-failover) | A stable address simplifies reconnection. It does not preserve a session. |
| [3. Initial state](#3-initial-state) | A database backup and a voter snapshot can require separate transfers. |
| [4. Membership](#4-membership) | Changing responders, voters and promotion candidates has different effects. |
| [5. Transport](#5-transport) | Source checks show five main native wait paths and one optional second wait. BiHA documents settings and feedback. |
| [6. Log contents](#6-log-contents) | WAL bytes, positions, control commands and application operations need different recovery procedures. |
| [Maintenance](#7-maintenance) | A stock server can still require external services, storage and coordinated updates. |

Count each dossier once per property. Modes can overlap. Counts describe this sample only. Mechanisms refer to dossier source checks unless marked **docs** (documentation) or **test** (saved result). Comparisons are interpretations. BiHA evidence is vendor documentation throughout. Linked names identify `architecture-analysis.md` and line ranges unless indicated. Dirac **D** references use `git show d555370925fd25ab600b719222c4be891769a09e:docs/research/existing-solutions/postgresql/dirac-pg-raft/<file>`.

## 1. Commit and replay

Receipt advances a local head. Commitment selects a prefix. Apply changes local state. Neither an index nor an LSN alone identifies a safe replacement writer.

| Approach | What stops, and what can still advance |
|---|---|
| Separate remote confirmation, 4/9 | [PostgreSQL:7–20][pg], [Patroni:9–19][pa] and [pg_auto_failover:18–28][af] can wait after local commit without limiting redo by consensus. [BiHA:9–21][bi] documents a COMMIT wait. No consensus redo limit is established for BiHA. A new primary can lack the old suffix. Isolate the old writer and repair divergent files before reuse. |
| WAL agreement, 3/9 | **Dirac** commits ledger operations before materializing WAL for local standby delivery. `fsync` also holds flush; `sync_rep` permits earlier local completion. Neither proves repair of every dirty page. [Barrier:72–80](dirac-pg-raft/commit-barrier-analysis.md), D `source-verification.md:63–75`. |
| Same group | [Neon:100–120][ne] counts durable complete records past the term-start check. Ordinary readers stop at locally known commitment capped by flush. Recovery can read farther. Page ingestion and persistence follow separately. |
| Same group | [PolarDB:88–106][po] checks follower WAL flush before normal descriptor acceptance. Agreement gates synchronous `XLogFlush` and streaming recovery reads. Truncating a log cannot undo arbitrary page writes. [Vote metadata:21–25][po] lacks a demonstrated durable sync. |
| Other state, 2/9 | [pgElephant:115–132][el] hands committed operations to a queue. Its Go apply index can precede the C effect. [Sawada:101–115][sa] can return success without processing entries. Neither gates PostgreSQL redo. |

**Test:** With `ANY 2 (b,c)` and only B present, B replayed a row before a fresh query on A saw it. Cancellation released A. Another unanswered commit survived local restart. This is stronger evidence about wait behavior than about promotion: the test had no election. [PostgreSQL experiments:9–11](postgresql-synchronous-replication/experiments.md).

**Sources:** [PostgreSQL §1][pg], [BiHA study:5–8](../biha.md), [Neon study:30–50](../neon.md), [PolarDB study:68–102](../polardb.md), row references and [wait modes](#5-transport).

## 2. Client failover

| Discovery | Work after a change |
|---|---|
| Product routing, 3/9 | Dirac selects one serving leader. Hosted [Neon:124–130][ne] routes by endpoint ID (docs). Optional [BiHA:25–31][bi] `proxima` waits for `LEADER_RW`. Reconnect through the router. Operators must also maintain the route. |
| Explicit multi-host examples, 4/9 | [PostgreSQL:24–30][pg] and [pg_auto_failover:9–13](pg-auto-failover/user-experience.md) document writable-host selection. [PolarDB:110–116][po] implements it in libpq. [BiHA:9–13](biha/user-experience.md) lists `proxima` P2L ports instead. This is the one overlap with product routing. Refresh the list. A read-write default cannot establish authority. |
| External routing | [Patroni:23–29][pa] exposes `/primary` or `/read-write` for a router. `/leader` can include a standby leader. Check shutdown or fencing separately. |
| Extension elections | [pgElephant:136–142][el] clients map a leader ID to a host. Local reads may lag. [Sawada:117–123][sa] provides no SQL failover endpoint. Neither election moves the SQL session. |

These are example paths, not exclusive driver capabilities. Dirac's [selection rule](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L86-L100) rejects ambiguous reports:

```cpp
    if (serving != 1)
      primary.reset();
```

The [change handler](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457) delegates to the relay or closes old primary bridges. **Test:** Three real nodes, hooks, `fsync`, both ledger sync flags, epoll and libpq 18.7. Controlled handover broke idle, active and open-transaction sessions. Three acknowledged rows survived. The uncommitted insert, prepared statements and subscriptions did not. TLS reconnection passed separately. No lost COMMIT reply or partition was injected.

The [upstream echo test](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L234-L257) keeps a fixed-node connection and cuts the old primary route. Its [three engines](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L266-L278) do not extend SQL test coverage. Periodic status cannot establish read freshness during a partition.

**Application rule:** Start a new session, restore settings, prepare statements and subscribe again. If a COMMIT reply is missing, check a durable operation ID before retry. A blind retry can duplicate work. No dossier verifies transparent transaction continuation or general outcome lookup (0/9).

**No verified example (0/9):** Moving a floating IP between hosts could preserve the destination address. It requires exclusive ownership and network convergence. Neither proxy routing nor an endpoint name demonstrates IP transfer. [HighGo inventory:259–263](README.md#21-highgo-ha--highgo) is an outside lead only. The VIP and Raft descriptions have no verified common version.

**Sources:** D `source-verification.md:144–148`, `experiments/user-experience/README.md:5–35`, [lifecycle:11–27](dirac-pg-raft/experiments/lifecycle/README.md), client sections above and [authority changes](#4-membership).

## 3. Initial state

| Copy and continuation | Failure boundary |
|---|---|
| Physical database backup, 6/9 | [PostgreSQL:32–38][pg], [Patroni:31–44][pa], [pg_auto_failover:42–48][af] and [BiHA:33–41][bi] support a physical copy followed by WAL from checkpoint redo. A slot retains future WAL but cannot fill a prior gap. Patroni's DCS dump is separate. |
| Same six: Dirac | Restore from the shared backup store. Check coverage of the backup end segment. Retry a newer copy on `EAGAIN`. `InstallSnapshot` supplies ledger state, not `PGDATA`. **Test:** 100000 rows after restore; a wiped member recovered under its old ID. Interrupted copy and foreign history remain open. |
| Same six: [PolarDB:118–126][po] | Copy physical files and consensus files, then use local checkpoint WAL. Compatibility across term or timeline changes remains unproved. |
| [Neon:132–140][ne], 1/9 | Select or synchronize history before requesting a page-server backup at an LSN. Ingest and garbage collection limit availability. A new voter separately pulls a retained timeline from a donor. |
| Extensions, 2/9 | [pgElephant:144–152][el] `835bf392` restores an indexed KV image before later entries. `bc816afe` lacks that image after compaction. [Sawada:125–131][sa] starts from local tables without a catch-up loop. Neither copies user tables. |

Neon also calls its transfer a base backup. Counting both kinds gives **7/9**. A completed copy does not confer [voting rights](#4-membership).

**Sources:** D `architecture-analysis.md:56–69`, [lifecycle:12–14](dirac-pg-raft/experiments/lifecycle/README.md), [Neon study:74–84](../neon.md) and §3 of the linked dossiers.

## 4. Membership

| Change | Quorum and interruption |
|---|---|
| Joint majorities, 1/9 | [Neon:142–150][ne] persists a joint generation. Votes and WAL need both majorities. The controller checks a new majority against old term/flush progress before finalizing. An outgoing minority can be down. A failed incoming pull can stall progress. Before final persistence, abort can restore the old set at a higher generation. After persistence, retry notifications instead. Compute is not a voter. |
| Other live voter paths, 4/9 | [PolarDB:128–136][po] first adds a learner. Descriptor lag controls promotion. A committed configuration changes one set. Removing one failed voter from three leaves both survivors necessary. Transfer leadership first. Check pending entries after timeout. |
| Same four | [pgElephant:154–162][el] uses the old majority for a single change. Apply changes the set. Adding voter four raises quorum from two to three before KV catch-up. Two voters cannot remove one unavailable peer. Leader removal can stall proposals. |
| Same four | [Patroni:46–56][pa] with PySyncObj 0.3.8 changes the leader's local set before append. Followers change on receipt and revert replaced changes. The leader rejects self-removal. This concerns DCS peers only. |
| Same four | [BiHA:43–51][bi] permits nonvoting admission and later voting. Switch leaders before removing the current leader. Verify that the target has stopped and has no children. Unreachability does not prove shutdown. Review election, write and sync thresholds separately. Internal transition order is unknown. |
| No consensus voters, 2/9 | [PostgreSQL:40–48][pg] reloads responders. [pg_auto_failover:50–58][af] changes registration and settings separately. Forced deletion does not stop a lost keeper's server. |
| No coordinated online change, 2/9 | Dirac fixes IDs by array position. Stopping one of three still requires two votes. `needs_backup` blocks candidacy but permits voting and replication. Restarting with edited lists has no agreed transition. [Sawada:133–139][sa] has local peer edits that can leave different majorities. |

**Failure example (inference):** With `ANY 1 (b,c)`, A can acknowledge after B flushes. If A fails, promoting C without recovering B's suffix can lose that write. This is the [PostgreSQL:46][pg] case. Neon has the clearest source evidence for intersecting configurations. The price is dependence on both majorities during transition. This comparison does not establish recovery time.

**Sources:** D `architecture-analysis.md:44–52`, [Neon study:64–72](../neon.md), [PolarDB study:114–120](../polardb.md), §4 above and [initial state](#3-initial-state).

## 5. Transport

| Inter-node path | Normal reply condition |
|---|---|
| Native physical stream, 4/9 | [PostgreSQL:50–68][pg] **docs:** `off` and `local` omit remote waits. `remote_write`, `on` and `remote_apply` request write, flush and redo respectively with eligible responders. `FIRST` selects by priority, `ANY` by count. |
| Same four | [Patroni:58–70][pa] supports asynchronous, priority and quorum modes. Strict mode can block instead of accepting local-only writes. [BiHA:53–67][bi] defaults to asynchronous. `ANY k MIN 0` can relax to zero. [pg_auto_failover:60–75][af] can emit `ANY 1` even for count zero. Inspect the active setting. |
| Custom inter-node WAL, 2/9 | [Dirac barrier:97–109](dirac-pg-raft/commit-barrier-analysis.md) feeds a native receiver locally. Peer ACK reports the matching index. Commit requires a majority and the current-term rule. Disk durability assumes `leader_sync` and `follower_sync` are both true. Both default to false (D `architecture-analysis.md:26`). `fsync` waits on apply. With `sync_rep`, FUSE uses native `SyncAcker` feedback; hooks use a custom wait. Feedback does not measure redo. |
| Same two | [Neon:152–164][ne] pushes WAL with custom COPY framing. Synthetic write and flush both report quorum. With `no_sync`, a majority no longer implies durable storage. Apply reports minimum shard disk consistency. Read replicas use physical receive. Direct page-server test mode omits voters. |
| Two parallel streams, 1/9 | [PolarDB:138–149][po] modifies physical transport and sends descriptors separately. Forced synchronization can require more than a majority. DMA waits inside flush. Disabling DMA removes this wait. Native SyncRep can add another wait. SQL `off` can defer agreement. DMA use of the separate library option `consensusAsync_` is unverified. **Docs:** a logger stores WAL without redo. |
| Extension RPCs, 2/9 | [pgElephant:164–170][el] sends peer messages after persistence. `kv_put=true` means queue admission at `bc816afe` and local C completion at `835bf392`. [Sawada:141–150][sa] sends votes and empty heartbeats over libpq. Neither uses native SyncRep for its operations. |

Source checks show native waits as a main option in **5/9**: PostgreSQL, Patroni, pg_auto_failover, Dirac and Neon. Including PolarDB's optional second wait gives **6/9**. Separately, [BiHA:65][bi] documents PostgreSQL settings and feedback (1/9). Its patched wait calls and cancellation behavior remain unknown.

**Sources:** §5 above, D `source-verification.md:63–75`, [PolarDB:104][po] and [commit boundaries](#1-commit-and-replay).

## 6. Log contents

| Unit | Producer and effect |
|---|---|
| WAL ranges, 2/9 | Dirac records a command with optional segment bytes under an index and term. Apply materializes WAL. [Neon:166–172][ne] sends term-qualified byte ranges without a separate Raft index. Page ingestion follows. Ranges can split records. |
| Position, 1/9 | [PolarDB:151–159][po] converts flushed progress into a timeline/end-LSN descriptor. One position can cover many records. Apply publishes a bound for separate redo. |
| Separate control, 4/9 | [Patroni:74–88][pa] applies conditional key operations. [BiHA:69–75][bi] does not disclose the election log format. [pg_auto_failover:77–83][af] updates monitor rows. [PostgreSQL:70–76][pg] has no Raft log. Only Patroni demonstrates a Raft control command in this group. |
| Extension state, 2/9 | [pgElephant:172–178][el] proposes one JSON put/delete for local KV apply. [Sawada:152–170][sa] intends one supplied text message. The disabled proposal path does not establish text execution. |

**No verified example (0/9):** general SQL transaction replay, logical row operations or page images as the consensus unit. SQL RPCs and page storage do not establish those mechanisms.

**Sources:** D `architecture-analysis.md:20–32`, §6 above and [transport](#5-transport).

## 7. Maintenance

**Five of nine** use stock PostgreSQL exclusively in the reviewed paths. **Three** require modified servers. **One** offers both. Counts below describe roles, not operating-system process totals. The last column estimates work unless marked **docs**. No comparable staff-hour, downtime or full fork-size measurements are available.

| System and core delta | Additional components | Upgrade and operator work |
|---|---|---|
| [PostgreSQL:5–11](postgresql-synchronous-replication/project-overview.md), none | No extra service required for streaming | Check responder policy, WAL retention and external promotion procedures. |
| [Patroni:5–13](patroni-raft/project-overview.md), none | Python manager, PySyncObj journal and dump, optional controller | Check dependency version and restore both histories. **Docs:** the Raft DCS backend is deprecated. |
| [pg_auto_failover:5–9](pg-auto-failover/project-overview.md), none | One monitor PG with extension, one keeper per data host | [Docs:24–32](pg-auto-failover/admin-experience.md): update hosts, restart monitor for extension update, verify keeper states. |
| [Sawada:7–15](masahiko-sawada-pg-raft/project-overview.md), none | PGXS C worker and libpq | Rebuild and check local election tables. No complete [recovery path](#3-initial-state). |
| [pgElephant:7–13](pgelephant-pgraft/project-overview.md), none | C worker, Go shared library, embedded etcd Raft, no etcd server | Match binaries and verify snapshot format, KV image and voters across versions. |
| [BiHA:5–9](biha/project-overview.md), vendor patches, size unknown | Preloaded extension and worker | [Docs:18–22](biha/admin-experience.md): for 18.6 update follower, switch, update others, switch back and update extension. Replace plain referee. |
| [Neon study:113–130](../neon.md), startup and feedback changes | [Local example:5–11](neon-safekeepers/admin-experience.md): compute, page server, safekeeper and broker. Three voters for one failure. Controller for changes. | Coordinate fork, extension, WAL protocol and storage versions. Hosted users delegate this work. |
| [PolarDB study:31–40](../polardb.md), commit, recovery and process changes | DMA child with C++ engine per participating server, optional loggers | Match server and DMA builds. Check both ports, backup files and persistence after restart. |
| Dirac, stock FUSE or [PG18.7 hooks patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L1-L223) | One node daemon per server, proxy, shared backup store, mount or preload | Patch only: `git apply --stat` gives 5 files, +109/−2 lines. Check mount permissions or port hooks and rebuild. No verified rolling upgrade. |

The stock-server paths avoid core patch maintenance. They still require [failure handling](#2-client-failover). A small patch does not measure the effort to validate flush ordering, restart or compatibility.

**Sources:** D `admin-experience.md:7–32,150–162`, deployment and upgrade references above, [PolarDB:9–13](polardb-x-paxos/project-overview.md).

[pg]: postgresql-synchronous-replication/architecture-analysis.md
[pa]: patroni-raft/architecture-analysis.md
[af]: pg-auto-failover/architecture-analysis.md
[bi]: biha/architecture-analysis.md
[ne]: neon-safekeepers/architecture-analysis.md
[po]: polardb-x-paxos/architecture-analysis.md
[el]: pgelephant-pgraft/architecture-analysis.md
[sa]: masahiko-sawada-pg-raft/architecture-analysis.md
