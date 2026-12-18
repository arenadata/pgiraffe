# dirac/pg-raft: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Focused source review; complete lifecycle audit remains unfinished.

## Scope and configuration

Custom C++ Raft replicates operation metadata and arbitrary WAL byte ranges. FUSE intercepts stock PG filesystem writes; hook mode requires the supplied PostgreSQL patch and preload library. `leader_sync` and `follower_sync` default false: durability conclusions below require both true. `commit_wait=fsync` and `sync_rep` have different page-persistence contracts. This section records the initial source traces; subsequent cluster runs and their limits are documented in the commit-barrier analysis.

Sources: [src/base/config.h:49–81](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81), [src/pg_raft_wal/pg_raft_wal.c:250–284](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L250-L284).

## Write, commit and replay

Backend changes shared pages and produces WAL. `async_publish` coalesces ranges under pending_mtx_, copies segment bytes into WriteOp; `async_fsync` takes remaining bytes under the same lock so an earlier write cannot appear after its flush barrier. In fsync mode the Raft completion callback releases PG only on success; error becomes no-consensus, hook PANIC. In sync_rep mode exec appends synchronously but PG flush returns before consensus completion; later committed progress releases the synthetic standby/custom wait. The hook installs no handlers when socket is empty. The commit hook is optional and its patched caller remains subject to synchronous settings. Native ordinary synchronous commit retains ProcArray membership during wait; this does not protect asynchronous settings, cancellation or restart.

Sources: [src/node/node_wal_tracker.cc:107–204](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [src/pg_raft_wal/pg_raft_wal.c:176–215](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch:145–163](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163).

## Protocol and committed materialization

Vote freshness is lexicographic term/index; TermFile persists vote through checked temp-write/fsync/rename/directory-sync. Election appends an empty current-term entry. Follower predecessor validation and optional sync precede success; leader commitment requires current term and includes its durable_idx. Ordered application writes the derived raft/wal before on_applied advances local WAL senders. A consensus follower receiving payload therefore need not replay it in PG. Membership is configured statically; no established online §6 transition path.

Sources: [src/raft/ledger.cc:1842–1963](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963), [src/raft/raft_server.cc:593–754](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [src/raft/raft_server.cc:900–952](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952), [src/raft/raft_server.cc:1208–1274](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274), [src/node/node.cc:470–485](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485).

## Restart, repair and snapshot installation

InstallSnapshot receives chunks into an install file, validates the complete header, sets needs_backup, saves metadata naming the pending install, replaces ledger, then clears the install reference. The implementation explicitly delegates a crash between these steps to Ledger::open. Node installed callback stops PG and queues physical restore. restore_latest_backup downloads scratch, restores PGDATA, moves backup WAL, sets GC floor from redo, and only then calls restored_backup; EAGAIN keeps needs_backup and retries. This is a staged ledger-plus-backup protocol, not an atomic PGDATA rename. Self-candidacy is disabled while needs_backup. Interrupted restore and restore filesystem durability still need runtime validation.

Sources: [src/raft/raft_server.cc:780–869](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [src/node/node.cc:254–298](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298), [src/node/node.cc:385–429](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [src/node/node.cc:516–566](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L516-L566).

## Failure schedules and serving boundary

Leadership loss fences tracker and kills PG; promotion waits for the local standby to flush through the selected WAL and for the new timeline to commit; it then attempts a checkpoint before traffic, but a checkpoint failure is only logged. Rejoin rebuilds pg_wal; if redo predates retained WAL it restores backup. No pg_rewind call is established in this path. Derived test schedule: sync_rep returns local flush; delay quorum; force checkpoint; lose leadership; rebuild only WAL and restart. Whether divergent heap/index/pg_xact survive must be tested: WAL replacement alone is not page undo. fsync-gated mode needs its own buffer-pressure test. A lost SQL COMMIT reply stays ambiguous; proxy disconnects bridges on primary change, with no durable request/result deduplication or SQL ReadIndex.

Sources: [src/node/node.cc:496–514](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [src/node/node.cc:620–740](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740), [src/node/node.cc:805–849](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849), [src/proxy/proxy.cc:440–457](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457).

## Install restart and physical copy details

Ledger::prepare_install scans all received records with verification, requires scan end exactly equal transfer size, syncs file and directory. Ledger::open completes metadata-named install by deleting old ledgers, renaming install and syncing directory; unnamed leftover install is discarded. Local TermFile is outside those named ledger deletions. PgInstance::restore deliberately preserves PGDATA directory inode, removes its contents, then invokes rsync -a from downloaded backup. The inspected copy path has no explicit fsync and no atomic directory switch. needs_backup is therefore a serving/election fence during recovery, not proof of durable physical installation; the next discriminating test is power failure after restored_backup clears the flag but before all copied data is durable.

Sources: [src/raft/ledger.cc:514–548](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L548), [src/raft/ledger.cc:1766–1840](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1840), [src/process/pg_instance.cc:434–460](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L460).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| TermFile; node-local | Stable checked replacement | Election/vote; never regress | Reopen separate from ledger install |
| Ledger; consensus thread | Sync controlled by flags | Append/truncate uncommitted suffix | Scan/install; snapshot header |
| raft/wal; apply path | Derived committed payload | Ordered materialization and GC | Ledger replay plus backup WAL |
| PGDATA; PG processes | Native pages/checkpoints | Execution precedes quorum | WAL rebuild or backup; rejected pages unresolved |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| Stable vote → TermFile | Temp/fsync/rename/dirsync; established on inspected path|
| Durable log → ledger sync flags | Conditional on both flags; partial|
| Apply → raft/wal → PG redo | Commit-gated materialization established; physical page repair partial|
| Snapshot → metadata/install → backup | Retry/election exclusion established; interrupted PGDATA installation untested|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Unchanged native WAL headers |
| Q2 | Separate sequential ledger index |
| Q3 | Term independent of TLI |
| Q4 | Ledger, vote/meta, WAL materialization, PGDATA |
| Q5 | Operation/byte ranges, not complete records |
| Q6 | Current-term empty entry |
| Q7 | External ledger, no dedicated rmgr |
| Q8 | Separate ledger term/index; no native-WAL term-map implementation. |
| Q9 | Ledger header plus separate backup |
| Q10 | Predecessor term/index checked |
| Q11 | WAL rebuild; page repair incomplete evidence |
| Q12 | No measured admission bound |
| Q13 | No rewind/rebuild cost measurements |
| Q14 | fsync gating versus sync_rep requires page tests |
| Q15 | needs_backup plus backup redo/retention |
| Q16 | Ordinary commit wait; modes change guarantee |
| Q17 | No SQL ReadIndex established |
| Q18 | No complete ordered-publication proof |
| Q19 | No request-bound read/lock proof |
| Q20 | Independent no-op then guarded promotion |

## Validation and incomplete coverage

The initial review did not build the project. The subsequent [commit-barrier analysis](commit-barrier-analysis.md) includes an isolated PG18.7/C++ build and executed checks: 56 component cases, the upstream three-node test in four modes and focused waiting/settings probes. Power loss, complete page repair and interrupted restore remain separate fault-test obligations.

[Brief dossier and previously checked sources](README.md).

Native PG comparison: the [PG17.6 SyncRep experiment](../experiments/native-syncrep-boundaries.md) distinguishes ProcArray wait, standby replay, cancellation and restart. This is a separate coordinator experiment on stock PG, not a test of this integration or its PG revision.
