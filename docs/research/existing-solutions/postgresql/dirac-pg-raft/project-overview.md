# dirac/pg-raft: project overview

English | [Русский](project-overview.ru.md)

[Architecture diagrams: separate FUSE and WAL hooks views](architecture-overview.md).

**dirac/pg-raft is an external PostgreSQL HA system that routes physical WAL through its own Raft implementation.** Its goal is to connect log replication, selection of a new primary and continuation of history after a failure.

The main implementation is written in **C++**. PostgreSQL continues to execute SQL, manage pages and perform recovery. Raft agrees on **the WAL bytes and operations produced by PostgreSQL**.

A public experimental project, licensed under [MIT](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/LICENSE). This description applies to the pinned revision below.

## Main programs

| Component | Purpose |
|---|---|
| **`pg_raft_node`** | Runs alongside each PostgreSQL server. Captures WAL, participates in Raft, stores the log and manages local PG: startup, shutdown, promotion, backup/restore. |
| **`pg_raft_proxy`** | A separate TCP proxy whose main port routes client connections to the current primary. |
| **`pg_raft_initdb`** | Starts a temporary PostgreSQL instance, creates and verifies the cluster's first backup. Nodes restore their initial PGDATA from that backup. |

Most internal components—Raft, WAL capture, backup and the local replication server—are part of `pg_raft_node`.

When the primary changes, the proxy closes connections routed to the former primary; clients must reconnect. This mechanism does not migrate an open SQL session.

The proxy forwards PG protocol bytes: repeated SQL requests are not deduplicated and no per-read Raft ReadIndex is implemented in the inspected path. A lost `COMMIT` response can leave the client uncertain about the transaction outcome.

## Integration with the PostgreSQL core

Uses the [shared integration classification](../integration-classification.md): FUSE is **class 1**; WAL hooks are **class 3**.

The project has two alternative modes. Classification applies to a particular mode; the presence of a loadable module alone does not imply support for stock, unpatched PostgreSQL.

| Mode | Integration class | PG source changes | Module inside PG | Where Raft is implemented |
|---|---|---|---|---|
| **FUSE** — default | External integration without PG patches | Not required | Not required | External C++ daemon `pg_raft_node` |
| **WAL hooks** | Core patch to support a module | Required: new hooks and call sites in WAL/SyncRep | C module `pg_raft_wal` via `shared_preload_libraries` | The same external `pg_raft_node`; the module forwards events and waits for responses |

**FUSE leaves PG code unchanged but intervenes in the critical WAL I/O path:** a userspace filesystem over `pg_wal` intercepts PostgreSQL's ordinary `write/fsync` operations. Absence of a patch does not imply compatibility with every PostgreSQL version, build, operating system or setting.

[How the FUSE mount, two `pg_wal` paths and `fsync` waiting work](architecture-overview.md#how-the-fuse-mount-and-wal-interception-work).

**The hooks mode is not integration solely through stock extension interfaces.** The patch adds `wal_write_hook`, `wal_flush_hook`, `wal_timeline_hook` and `sync_rep_wait_hook`. It allows a handler to replace local WAL fsync and the normal SyncRep wait; this changes critical path behavior rather than merely adding notifications. The C module forwards events to the external daemon over a Unix socket. Elections, Raft log replication and Raft commit calculation remain external.

**Capture and quorum waiting are separate settings.** `wal_capture=fuse|hook` selects how WAL is captured. `commit_wait=fsync|sync_rep` selects where Raft commit is awaited: WAL flush or PG's synchronous replication path. The defaults are `fuse` and `fsync`. In `sync_rep` mode, FUSE uses a synthetic synchronous standby (`SyncAcker`), while hooks use the patch's `sync_rep_wait_hook`.

## Consensus layer

`RaftServer` runs elections with a `(lastLogTerm, lastLogIndex)` freshness check, uses PreVote and replicates the ledger through AppendEntries. A new leader appends an empty entry from its own term. Advancing commit by counting a majority requires a current-term entry; its preceding prefix commits with it. These are mechanisms of the project's own implementation, rather than calls to external etcd or another Raft service.

Membership and quorum come from `config.servers`: a majority is `floor(N/2)+1`. Online membership changes through joint consensus were not found in the inspected paths. Restoring a node's data should not be interpreted as an implemented voting membership change protocol.

## Data path

```text
Client → proxy → PostgreSQL primary
                       ↓ generates WAL
                   WAL capture
                       ↓
             Raft between pg_raft_node processes
                       ↓ Raft commit → materialize into raft/wal
             local replication server
                       ↓
           PG standby: walreceiver → pg_wal
                       ↓
               startup/recovery → redo
```

The diagram shows transfer from a primary to a standby on another server; each PostgreSQL instance has its own adjacent `pg_raft_node`.

**Raft transports WAL between nodes; a local standby receives it through pg-raft's implementation of PostgreSQL's physical replication protocol.** The ordinary PG `walreceiver` receives the stream and writes WAL; a separate `startup/recovery` process performs redo. WAL received by a standby is not published back into Raft: the tracker publishes new entries only in leader mode.

PostgreSQL itself returns the SQL `COMMIT` response. Waiting for Raft commit is integrated into its flush/SyncRep path; that wait does not require PG redo to finish on other nodes.

## How the logs relate

| Store | Role |
|---|---|
| **Raft ledger** | A separate log with Raft term/index, WAL operations and their associated bytes. One entry need not correspond to one complete PG WAL record. |
| **`raft/term`, metadata** | Separate control data: current term and vote, plus state for compaction and ledger recovery. |
| **`raft/wal`** | Derived WAL segments and timeline history. In the normal path, `apply_entries` materializes only entries up to and including the Raft commit index here. |
| **PG `pg_wal`** | The WAL PostgreSQL itself uses: the primary writes through the selected capture mechanism; the standby receives it from the local replication server. In FUSE mode, the mount's backing directory is `pg/pg_wal`. |
| **PGDATA** | The database's pages and control state, modified by PostgreSQL. Rebuilding WAL does not restore all of PGDATA. |

**Raft apply here means materializing WAL operations; PG redo means applying WAL to database pages.** These are separate stages. The normal local sender advances according to `flushed_lsn` from the applied Raft state; before promotion, the code separately delivers WAL to the standby up to that state's `wal_end`.

Raft term/index and PostgreSQL timeline/LSN are distinct coordinates. The project does not add a Raft term to each native PG WAL record.

## From Raft leader to PG primary and back

1. **Startup:** if usable PGDATA is absent, the node restores a backup; PostgreSQL starts as a standby of the local replication server. It becomes a primary later, after elections and a separate promotion sequence. In the PreVote path, local PG replay lag may temporarily postpone candidacy.
2. **Promotion:** the code waits for the local standby to receive and flush through the applied Raft state's `wal_end`, installs agreed timeline history, invokes PG promotion and waits for recovery to end. The new timeline must pass Raft commit. It then attempts a `CHECKPOINT`, connects `SyncAcker` if needed and sets `serving=true`. A checkpoint failure is only logged and does not block the transition to serving.
3. **Routing:** the proxy receives status over HA connections and selects the single node reporting `serving`, which indicates a leader ready to serve PG. Winning an election alone does not make a node accessible through the proxy's main port.
4. **Leadership loss / rejoin:** the callback fences the tracker and kills local PostgreSQL. The node then rebuilds `pg_wal` from `raft/wal` and restarts PG as a standby; it uses a backup if required WAL is missing. After an unclean exit, the `running` marker also triggers WAL reconstruction. The inspected rejoin path does not invoke `pg_rewind`.

## Backup, snapshot and log compaction

`pg_raft_initdb` creates the first backup; subsequent backups are taken from a running standby using `pg_basebackup` and verified. `DirBackupStore` stores them in a configured filesystem directory; recovering nodes need access to these backups. This is a separate state transfer path, rather than the payload of ordinary AppendEntries. Ledger/WAL retention is tied to the latest backup and the local PG redo position.

**Raft InstallSnapshot does not transfer a complete PGDATA:** it transfers a ledger file with boundary state and entries. Installation sets `needs_backup`; the node restores a physical backup and catches up with the log. Until the backup joins up with retained WAL, the flag stays set and the node does not start its own elections. This coordinates two recovery components rather than atomically installing a single database snapshot.

## Relevance to PGiraffe

The project provides a concrete way to place **the agreement boundary before WAL delivery to a standby**, and to integrate quorum waiting into the primary's WAL flush/commit path. SQL on the primary executes and modifies pages before agreement on the resulting WAL; this boundary alone does not establish correct repair of those pages after an uncommitted suffix is discarded.

**The defaults are `leader_sync=false` and `follower_sync=false`: quorum acknowledgement does not require ledger disk synchronization on the ACK path.** FUSE + `sync_rep` permits interruption of the quorum wait. PG settings also matter: `synchronous_commit=off` permits an early client response, while `local/off` do not enable the SyncRep wait. PGDATA durability after suffix removal and interrupted restore requires separate checks. See the [architecture analysis](architecture-analysis.md) for details and the [brief dossier](README.md) for findings and limits.

The detailed [Raft commit-barrier analysis](commit-barrier-analysis.md) covers interception reachability, `wal_sync_method`, local/archive recovery paths and synthetic `SyncAcker` feedback. PG18.7 and the C++ components were built for that review; 56 component cases and the upstream three-node test in all four modes passed. These checks do not establish power-loss safety or complete PGDATA repair.

## Evidence basis

Inspected revision: [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef), 2026-12-18. The initial overview was rechecked against source; subsequent build and runtime results are recorded in the commit-barrier analysis above.

- Node composition and programs: [node/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/Jamfile#L1-L35), [proxy/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L21-L29).
- Initial database and backup creation: [init_cluster](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108).
- Node startup, backup restore and local sender: [Node::start](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L195-L357).
- Closing connections to the former primary: [Proxy::on_primary_change](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457).
- Capture and wait modes: [Config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81); module loading and standby connection: [Node::write_standby_config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L456).
- FUSE capture: [write/fsync](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L86-L125); hook installation: [_PG_init](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L251-L284).
- FUSE mount or plain WAL directory attachment: [Node::attach_wal](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L793); core changes in hooks mode: [complete PostgreSQL patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch).
- Leader WAL publication and commit waiting: [NodeWalTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L56-L204).
- WAL command format: [wal_types.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L1-L94); materialization after Raft commit: [apply_entries](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274).
- Local WAL sender advancement: [Node::on_applied](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L478), [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L667).
- Elections, empty entry and commit: [make_leader / RequestVote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [PreVote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1091-L1145), [commit](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1223), [quorum](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L1-L35).
- Control state: [TermFile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963); promotion completion and fencing/rejoin: [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L670-L740), [step-down](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [rejoin](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849).
- Proxy selection of a serving node: [LeaderTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L117).
- Backup and retention: [creation](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1043), [restore](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [retention](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L570-L590), [compaction](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1310-L1385).
- Physical backup and its store: [PgInstance](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L446), [DirBackupStore::get](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L223-L238).
- Snapshot installation and suppression of the node's own elections: [install](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [make_candidate](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L558-L591).
