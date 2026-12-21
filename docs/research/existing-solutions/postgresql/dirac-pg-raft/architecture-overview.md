# dirac/pg-raft: architecture at a glance

English | [Русский](architecture-overview.ru.md)

A UML-style deployment and component overview: **node boundary → PostgreSQL → separate `pg_raft_node` process → internal components → files**. Based on revision [`c7e4fd01`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). This is the first level of the architecture map; Raft internals remain collapsed into `RaftServer`.

The project has **two WAL capture modes**. The quorum-wait setting `commit_wait` is independent of them: it does not introduce a third PostgreSQL integration approach.

The diagrams show hybrid replication: **Raft RPCs between machines, the PG physical replication protocol within a node**. The [short answers on log boundaries and built-in replication](commit-barrier-analysis.md#question-1) and [four replication stages](commit-barrier-analysis.md#replication-mechanism) also explain the conditional `SyncAcker` channel collapsed in the diagram.

## 1. FUSE — unpatched PostgreSQL

![FUSE architecture](diagrams/architecture-fuse.svg)

[Open SVG](diagrams/architecture-fuse.svg) · [PNG](diagrams/architecture-fuse.png)

PostgreSQL performs ordinary file I/O. A FUSE mount over `pg_wal` routes it to `WalFuseOps` inside the external `pg_raft_node`. WAL is written into files in the `pg/pg_wal` backing directory, while `NodeWalTracker` passes operations and bytes to `RaftServer`. No PG core patch or in-PG module is required: **integration class 1**.

### How the FUSE mount and WAL interception work

**FUSE — Filesystem in Userspace:** an OS mechanism that lets an ordinary process implement a filesystem. An application calls familiar `open/read/write/fsync` operations, and the OS kernel forwards them to a userspace handler. In Dirac, that handler is `WalFuseOps` inside `pg_raft_node`. [FUSE definition](https://docs.kernel.org/filesystems/fuse/fuse.html).

**The FUSE mount attaches this filesystem at `PGDATA/pg_wal`.** To PostgreSQL, the directory remains an ordinary path to WAL files; Dirac handles operations on them. Two paths under the common `wdir/node<N>/` root have different roles:

| Path | Role |
|---|---|
| `data/pg_wal/` | FUSE mount point: the path PostgreSQL uses |
| `pg/pg_wal/` | Backing directory: contains the files whose mappings receive WAL bytes from the handler |

`Fuse::start` calls `fuse_mount`, registers the callback table through `fuse_new` and runs the FUSE loop in a thread of `pg_raft_node` itself. Dispatch forwards calls to the `WalFuseOps` object; no separate long-running handler process is created. `WalFuseOps::op_open` recognizes a WAL segment name and associates the FUSE handle with `WalFuseSegment`. Other handles use ordinary `FuseOps` passthrough to the backing directory.

The write path for a recognized WAL segment is:

```text
PG: open(data/pg_wal/<segment>) → fd
PG: write/pwrite(fd, bytes, ...)
  → OS / FUSE → WalFuseOps in pg_raft_node
  → WalFuseSegment → MAP_SHARED mapping of pg/pg_wal/<segment>
  → NodeWalTracker → pending ranges → RaftServer
```

This is **WAL interception at the file-operation level**. Bytes first enter the backing-file mapping; this does not yet confirm disk persistence. The tracker may coalesce ranges and defer publication until the size threshold or the next flush. **An ordinary `write` does not itself wait for a quorum**, and one `write` need not correspond to one Raft entry. The Raft ledger receives its own copy of the selected bytes.

On the primary, the default **`commit_wait=fsync`** mode uses `op_fsync → WalFuseSegment::fsync → NodeWalTracker::async_fsync` to await the Raft callback. That callback runs after Raft commit and ordered Raft apply: preceding WAL operations have already been materialized in `raft/wal`. It does not await PG redo. The separate FUSE `op_flush` callback returns 0 for such a WAL handle and is not the consensus gate.

The purpose of interception is to **control when WAL I/O completes**. For this specialized path, `NodeWalTracker` does not call local `msync/fsync` on the backing file: durability relies on the Raft ledger and its synchronization settings, which default to off. In `sync_rep` mode, the flush callback completes after local append and quorum waiting moves to the separate channel below. In follower mode the tracker does not publish received WAL and completes this `fsync` without waiting for a quorum; in fenced mode it returns an error.

By the time interception occurs, SQL on the primary is already executing and producing WAL. PostgreSQL code remains unpatched; the external filesystem changes its file I/O behavior. This describes the traced path, rather than proving coverage of every way PostgreSQL creates and uses WAL files.

**Barrier conditions:** the project defaults to `fdatasync`, `fsync=on`, `synchronous_commit=on`. FUSE `O_SYNC/O_DSYNC` writes did not call tracker fsync on the tested mount; `open_sync/open_datasync` are not equivalent replacements. `op_create` uses passthrough; normal PG18.7 attaches capture by reopening the final name after `xlogtemp`. See the [commit-barrier analysis](commit-barrier-analysis.md) for the complete chain, native callers and executed checks.

Evidence: [node directories](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L174-L186), [mount and FUSE loop](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse.cc#L51-L76), [callback dispatch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse_ops.cc#L351-L379), [WAL recognition and callbacks](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L43-L125), [backing-file writes and callback wait](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L158-L227), [publication and wait modes](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [ledger byte copy](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L228-L273), [apply/callback ordering](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274), [sync flags](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81).

## 2. WAL hooks — PG patch and loadable module

![WAL hooks architecture](diagrams/architecture-hook.svg)

[Open SVG](diagrams/architecture-hook.svg) · [PNG](diagrams/architecture-hook.png)

The patched core calls `pg_raft_wal`, loaded through `shared_preload_libraries`. The module communicates over a Unix socket with the external daemon's `WalHookServer`. A `W` request carries the written range's coordinates, **while the daemon reads WAL bytes from the file through mmap**; the write-hook's `data` argument is not forwarded. `F` and `C` handle flush/commit waits; `T` transfers timeline history, including its contents. This mode does not use FUSE: **integration class 3**.

## Shared architecture and diagram conventions

- **Client path:** `pg_raft_proxy` forwards the PG protocol to the node reporting `serving`. The diagrams show the proxy's main port; direct PG connections and additional proxy ports are omitted.
- **Replication path:** nodes exchange Raft RPCs carrying ledger records and WAL payload. Committed entries are materialized into `raft/wal`; the local replication server serves this WAL to the ordinary PG walreceiver. Normal streaming is bounded by `state.flushed_lsn`; before promotion, the sender is separately advanced to `state.wal_end`, with timeline boundaries also enforced. Bytes existing in `raft/wal` do not mean the whole file may already be served. The recovery process performs redo. **Raft apply and PG redo are separate stages.**
- **Component coverage:** primary capture and standby-local sending are expanded. Both components actually exist on every node. Received standby WAL is not republished to Raft; the tracker publishes only in leader mode. In hooks mode the module is installed on the standby too, but its internals are collapsed in the diagram.
- **Control:** `Node/PgInstance` inside the daemon starts, stops and promotes PG; Raft leadership and a ready PG primary are distinct stages. These connections are separate from SQL and WAL.
- **Bootstrap and backup:** `pg_raft_initdb` is a separate one-off utility with a temporary PG instance. Running nodes create and restore physical backups through filesystem-based `DirBackupStore`. The working backup/restore connection is expanded for B; A can also restore backups. Here `BackupStore` is a directory rather than a separate network service.
- **Scale:** the primary and one standby are expanded; the collapsed box represents other members from `config.servers`. This does not imply a two-node quorum. Separate direct Raft connections from A to B and to other members are shown; the code has no shared bus or intermediary.

Arrows show logical flows, not the initiator of `connect` or execution order. PG walreceiver connects to the local sender; the green arrow shows WAL data flowing in the opposite direction. The proxy initiates HA connections and receives heartbeat/status; orange arrows show status responses. `ledger ACK` refers to AppendEntries rather than PG redo. SQL on the primary can modify pages before WAL agreement; committed in the diagram means Raft commit rather than SQL `COMMIT`.

### Independent wait setting

[Detailed four-mode explanation](commit-barrier-analysis.md#four-modes): native PG walreceiver is used on standbys in every mode; a PG walsender for quorum waiting is needed only in FUSE + `sync_rep`.

| `wal_capture` | `commit_wait=fsync` | `commit_wait=sync_rep` |
|---|---|---|
| `fuse` | Wait for Raft commit in FUSE `fsync` | Flush returns after local append; waiting uses `SyncAcker` and native SyncRep |
| `hook` | Wait through the flush-hook and `WalHookServer` response | Wait through the added `sync_rep_wait_hook` and request `C` |

In FUSE + `sync_rep`, **`SyncAcker` is distinct from `WalSenderServer`**: it connects over TCP loopback to the native PG walsender with `application_name=pg_raft` and reports bounded Raft progress. This conditional channel is identified by a caption. In hooks + `sync_rep`, request `C` is used instead; the module and server remain in the same processes.

The diagrams do not establish durability: `leader_sync` and `follower_sync` default to off; PG settings and wait cancellation change guarantees. All file operations, ACK callbacks, page repair, snapshot install and failure transitions are not expanded here. See [project-overview](project-overview.md) and the [architecture analysis](architecture-analysis.md) for details.

## Mapping blocks and connections to source

| Diagram element | Evidence in pinned source |
|---|---|
| Separate programs and node composition | [node/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/Jamfile#L1-L35), [proxy/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L21-L29) |
| FUSE, backing directory and hooks without FUSE | [Node::attach_wal](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L793), [FUSE write/fsync](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L86-L125) |
| Module, patch and separate WAL byte path | [_PG_init](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L251-L284), [write/flush hooks](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [IPC protocol](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.h#L5-L26), [PG patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L175-L195) |
| Capture → tracker → Raft | [NodeWalTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [W request handler](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L57-L82) |
| Separate ledger and materialized WAL | [RaftServer construction](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L9-L36), [apply_entries](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274) |
| Local replication server and PG standby | [sender creation](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L317-L357), [primary_conninfo](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L456), [on_applied](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L478) |
| Status → proxy and PG control | [LeaderTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L117), [step-down](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740) |
| First backup and ongoing backups | [init_cluster](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108), [maybe_backup](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1043), [restore](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429) |
| Configuration axes and ACK limits | [Config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) |

## Updating the images

The editable source is [build_architecture.py](diagrams/build_architecture.py), shared by both modes and languages. `python3 diagrams/build_architecture.py` regenerates four SVGs without third-party Python packages. `--png` also exports PNGs and requires Playwright and Chromium (`--chrome /path/to/chromium`). SVG blocks contain source links.

Revision references, rendering and readability were checked. No product build or PG cluster was run to create these diagrams.

[Deep source review of the diagrams: connection matrix, corrections and permitted simplifications](diagram-review.md).
