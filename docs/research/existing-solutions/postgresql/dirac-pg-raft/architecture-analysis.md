# dirac/pg-raft: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Initial source review; the five-question recheck and lifecycle tests were added on 2026-12-21. The full fault audit remains incomplete.

<a id="coverage-of-the-five-analysis-questions"></a>

## Coverage of the six Analysis Questions

The lifecycle recheck used the first five questions on 2026-12-21. This map uses the current [six-question framework](../analysis-questions.md) at the same source revision. The [Q1–Q20 list](#q1q20-answers) below uses separate numbering.

| Question | Answer and evidence | Remaining verification |
| --- | --- | --- |
| 1. Raft log / PG WAL | The [barrier analysis](commit-barrier-analysis.md#question-1) covers the mechanism, settings and earlier executed probes | Power loss, all PGDATA write paths and complete repair remain open |
| 2. Client failover | [Routing, waits and disconnection](#client-failover) traced across all three relay engines; libpq checked on a real cluster | Other drivers and network failures; a lost COMMIT reply needs a separate scenario, and deduplication is absent |
| 3. Initial state / catch-up | [Backup-store → PGDATA → WAL](#initial-state) traced; normal backup/restore and wiped-member recovery with InstallSnapshot passed | Crashes during installation, foreign backup history and power-loss durability remain unchecked |
| 4. Membership changes | [Membership is fixed](#membership); a safe online transition is absent from the inspected configuration/protocol paths | An implementation limitation, not an unanswered question about an existing mechanism |
| 5. Replication implementation | The [hybrid design](commit-barrier-analysis.md#question-5) is explained across four stages and all capture/wait modes | Durability guarantees depend on the limits of Question 1 |
| 6. Exact log contents | [Ledger records](#6-exact-log-unit-and-application) carry a Raft index and term, a WAL command and optional segment bytes. Raft apply materializes WAL before separate PostgreSQL redo | An entry or materialized byte boundary does not identify a complete WAL record, SQL transaction or replay point |

New results: [six upstream cases and a libpq scenario](experiments/lifecycle/README.md). Neither the table nor successful normal scenarios establish complete fault tolerance.

## Scope and configuration

Custom C++ Raft replicates operation metadata and arbitrary WAL byte ranges. FUSE intercepts stock PG filesystem writes; hook mode requires the supplied PostgreSQL patch and preload library. `leader_sync` and `follower_sync` default false: durability conclusions below require both true. `commit_wait=fsync` and `sync_rep` have different page-persistence contracts. This section records the initial source traces; subsequent cluster runs and their limits are documented in the commit-barrier analysis.

Sources: [src/base/config.h:49–81](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81), [src/pg_raft_wal/pg_raft_wal.c:250–284](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L250-L284).

## Write, commit and replay

Backend changes shared pages and produces WAL. `async_publish` coalesces ranges under pending_mtx_, copies segment bytes into WriteOp; `async_fsync` takes remaining bytes under the same lock so an earlier write cannot appear after its flush barrier. In fsync mode the Raft completion callback releases PG only on success; error becomes no-consensus, hook PANIC. In sync_rep mode exec appends synchronously but PG flush returns before consensus completion; later committed progress releases the synthetic standby/custom wait. The hook installs no handlers when socket is empty. The commit hook is optional and its patched caller remains subject to synchronous settings. Native ordinary synchronous commit retains ProcArray membership during wait; this does not protect asynchronous settings, cancellation or restart.

Sources: [src/node/node_wal_tracker.cc:107–204](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204), [src/pg_raft_wal/pg_raft_wal.c:176–215](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L215), [external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch:145–163](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163).

## Protocol and committed materialization

Vote freshness is lexicographic term/index; TermFile persists vote through checked temp-write/fsync/rename/directory-sync. Election appends an empty current-term entry. Follower predecessor validation and optional sync precede success; leader commitment requires current term and includes its durable_idx. Ordered application writes the derived raft/wal before on_applied advances local WAL senders. A consensus follower receiving payload therefore need not replay it in PG. Membership is configured statically; no established online §6 transition path.

Sources: [src/raft/ledger.cc:1842–1963](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963), [src/raft/raft_server.cc:593–754](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [src/raft/raft_server.cc:900–952](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952), [src/raft/raft_server.cc:1208–1274](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274), [src/node/node.cc:470–485](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485).

### 6. Exact log unit and application

**Verified implementation.** PostgreSQL executes SQL and produces physical WAL. The leader's tracker merges pending writes for one segment. It submits a `WriteOp` when the pending range reaches the configured threshold. Otherwise the next `FlushOp` can carry those bytes; a flush with no pending bytes still creates a barrier entry. The ledger record has an index and term, serialized `WalCommand` metadata and, when `wal_bytes()` returns a nonempty range, the bytes for `[offset, offset + size)` of `cmd.segment`. The term-start entry has an empty command and no WAL bytes. A `TimelineOp` carries history text in the command metadata. These entries agree on database WAL and history, with no SQL or logical row-change stream. See [tracker writes](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L143), [flush encoding and wait](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204), [record header and payload](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.h#L47-L66), [`WalCommand` and byte ranges](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L74-L105), [timeline fields](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L8-L18) and [term-start entry](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L613-L627).

A byte range can cover part of one PostgreSQL WAL record or multiple records. The [Raft apply loop](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1253) processes the committed prefix in order. It writes the bytes into `raft/wal`, updates Raft state and writes timeline history before notifying the node of apply. The [notification path](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485) advances the normal local sender through applied `flushed_lsn`. PostgreSQL's native standby then does physical redo. [Index-to-LSN mapping and all three log representations](commit-barrier-analysis.md#2-positions-what-actually-advances) explain why applied index, materialized WAL end and PG replay cannot substitute for one another.

The [apply loop writes the WAL before publishing state](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1243-L1245):

```cpp
    write_wal(e, *batch.at(next - 1).wal);
    state_.apply(idx, e);
    publish_state();
```

<a id="membership"></a>

## Membership: static configuration, not online reconfiguration

**A member is identified by its index in `config.servers`; vote counts and quorum size are set when RaftServer is constructed.** `Config` reads the TOML list at startup, and the main process waits for SIGTERM/SIGINT; no membership-reload handler is present. `MatchIndexes` fixes `floor(N/2)+1`, and the peer manager creates a connection array of that size. [Configuration][life-config], [startup][life-main], [sizes][life-members], [quorum][life-quorum], [peers][life-peers].

The Raft request types, client API and `WalCommand` variants were checked: there is no membership-change operation, replicated configuration entry or old/joint/new transition. Do not describe TOML edits and rolling restarts as a safe membership protocol for this revision. Stopping a server does not change the quorum denominator; two of three configured members remain required. [RPC types][life-rpc], [client API][life-client-api], [commands][life-commands].

- **Returning an existing member:** the same ID and membership, with a new PGDATA/ledger copy if needed. This covers the wiped-node scenario, not admission of a new voting ID.
- **Data admission:** `needs_backup` prevents self-election/accepting RequestElection, but not voting and replication. It is not a learner or quorum exclusion; the flag is cleared after checking backup/retained-WAL coverage. Raft also has separate startup/vote guards. [Election guard][life-election], [RequestElection][life-request-election], [coverage check][life-restored], [test][life-needs-test].
- **Leader departure:** `stepdown()` attempts to transfer leadership to a caught-up member through RequestElection. An ordinary stepdown can be canceled on timeout if handover fails. This transfers a role within the existing membership; it does not remove the leader from the configuration. [Handover][life-handover], [timeout][life-step-timeout].

## Restart, repair and snapshot installation

InstallSnapshot receives chunks into an install file, validates the complete header, sets needs_backup, saves metadata naming the pending install, replaces ledger, then clears the install reference. The implementation explicitly delegates a crash between these steps to Ledger::open. Node installed callback stops PG and queues physical restore. restore_latest_backup downloads scratch, restores PGDATA, moves backup WAL, sets GC floor from redo, and only then calls restored_backup; EAGAIN keeps needs_backup and retries. This is a staged ledger-plus-backup protocol, not an atomic PGDATA rename. Self-candidacy is disabled while needs_backup. Interrupted restore and restore filesystem durability still need runtime validation.

Sources: [src/raft/raft_server.cc:780–869](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [src/node/node.cc:254–298](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298), [src/node/node.cc:385–429](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [src/node/node.cc:516–566](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L516-L566).

<a id="initial-state"></a>

### Physical copy and its alignment with the log

1. **Source:** `pg_raft_initdb` uses a temporary PG for the initial backup; later backups come from a running standby through `pg_basebackup -X stream` and are verified. `DirBackupStore::put` copies into a temporary directory, fsyncs the tree, renames it and syncs the store root. Publishing a backup and installing PGDATA later are distinct operations. [Bootstrap][life-init], [producer][life-producer], [backup/verify][life-backup], [store publication][life-store-put].
2. **Data delivery:** `Node::restore_latest_backup` reads `config.backup_store` accessible to the node, copies the backup to local scratch, clears the existing PGDATA contents and runs `rsync -a`. Cross-machine access to this filesystem store must be supplied externally. This is Node's active path, not automatic PGDATA transfer through AppendEntries. The `SnapshotRequest` comment describes a separate API; Node does not connect its `backup_provider`, so the type's presence does not establish network-backup bootstrap. [Restore][life-restore], [copy][life-pg-copy], [store get][life-store-get], [provider][life-provider].
3. **Coordinates:** recovery starts from the backup redo/checkpoint using its bundled WAL; PG then requests continuation from the local sender. Retention keeps the log from the segment containing the backup End-LSN and also accounts for local PG redo. `restored_backup` compares the first retained segment's start with the backup End-LSN segment; a stale copy leaves `needs_backup` set, returns EAGAIN and retries a newer backup later. This checks segment coverage, not a PGDATA certificate at a specific Raft index or complete timeline-history compatibility. [Retention][life-retention], [segment floor][life-keep], [coverage][life-restored], [retry][life-retry].
4. **Raft snapshot:** when the required predecessor has been removed, the leader transfers its first retained ledger file with header state, then resumes AppendEntries. InstallSnapshot sets `needs_backup` and triggers PG shutdown/separate restore; the RPC does not carry PGDATA. Coverage verification clears the flag, but does not change voting membership. [Snapshot send][life-snapshot-send], [install][life-install], [restart][life-restart].

Normal scenarios were executed: a standby backup restored with 100000 rows; after wiping a configured member's entire directory, InstallSnapshot and restore were observed, then replay progress and 1200 history rows matched. This tests the same ID returning with a common store. Interrupted copy, power loss and a backup from incompatible history were not checked. [Results](experiments/lifecycle/README.md).

<a id="pg-role-transitions"></a>

## PostgreSQL role changes: triggers and configuration

**Raft roles and PostgreSQL roles change through different mechanisms.** The external `pg_raft_node` receives a Raft event and manages its local PG: it promotes a running standby using native promotion, but stops the former primary and starts it again as a standby. A single GUC rewrite or SIGHUP does not perform that reverse transition here. Clarified on 2026-12-21 against the same revision.

```text
Raft leadership → Node::promote → PG promotion → ready PG primary
Leadership loss → fencing + PG shutdown → WAL/config → PG standby startup
```

### What initiates failover processing

- **New leader:** missing heartbeats until the election timeout starts PreVote/elections. After majority votes, the implementation appends a current-term no-op; `became_leader` fires after commitment through the ledger end, rather than immediately after counting votes. `Node::Observer → on_became_leader` records the term, sets `role_changed_` and wakes the separate `Node::transitions` thread, which calls `promote(term)`. [Timer][role-timeout], [no-op][role-noop], [full leadership][role-full], [observer][role-observer], [thread][role-loop].
- **Former leader:** processed leadership loss, for example on observing a higher term, invokes `stepped_down → Node::on_stepped_down`. Fencing and PG termination happen immediately in the callback; the transition thread prepares and restarts PG through `demote()`. This is a local response to a detected event, not a remote command from the new leader to the old PG. [Raft transition][role-follower], [term][role-term], [callback][role-events], [demote][role-demote].
- **PG itself fails:** the poller detects process exit. On a leader it fences and calls Raft `stepdown()`; on a follower it schedules a standby restart. `restart_after_crash=off` disables PG's autonomous crash restart, leaving WAL preparation to the daemon. A wholly unavailable machine rejoins after its own startup; the new leader does not rewrite its configuration over the network. [Poller][role-poll], [setting][role-config], [unclean startup][role-unclean].

### Standby → primary: native promotion

1. **Prepare data:** `Node::promote` checks its Raft term, advances local senders to the applied Raft state's `wal_end` and waits for **reported standby flush** through that LSN. This is not a separate full-PG-redo check. It then installs committed timeline history files. If an earlier leadership loss left `needs_restart_`, a standby restart happens first. [Preparation][role-promote].
2. **Request PG promotion:** the tracker enters leader mode before new WAL generation. `PgInstance::promote` creates a `promote` file and sends the postmaster `SIGUSR1`; Node waits for `pg_is_in_recovery() = false`. A running standby is promoted without a full PG restart. [Invocation][role-promote], [file and signal][role-pg-promote].
3. **Let PG finish recovery:** `FinishWalRecovery` stops walreceiver and disables standby mode; PG selects a new timeline and removes `standby.signal`. The daemon need not separately disable walreceiver or remove `primary_conninfo`: a retained connection setting does not by itself start a receiver outside recovery. [Native recovery exit][role-native-finish], [timeline and signal file][role-native-signal].
4. **Enable service:** the daemon waits for the new timeline to commit through Raft, attempts `CHECKPOINT`, creates `SyncAcker` only for FUSE + `sync_rep`, then sets `serving=true`. Checkpoint failure only logs a warning; a failed wait for flush, recovery exit or the new timeline requests `stepdown()` if the node still leads that term. The request does not guarantee completed leadership transfer; see [handover limits](#membership). The proxy selects a ready `serving` node. [Promotion completion][role-promote-end], [routing](#client-failover).

### Primary → standby: stop, prepare and start again

1. **Close the old write path:** `on_stepped_down` fences the tracker, disables `SyncAcker`, forcibly terminates PG, sets `needs_restart_=true` and wakes the transition thread. The old SQL process does not enter recovery in place. [Callback][role-events], [kill][role-pg-kill].
2. **Prepare recovery:** `demote → restart_as_standby` completes stop/reap, detaches FUSE or resets hook mappings, then rebuilds working `pg_wal` from `raft/wal`. Missing required redo WAL triggers backup restore; `demote()` also attempts restore after a failed ordinary restart. This rejoin path does not invoke `pg_rewind`. [Restart][role-rejoin], [fallback][role-demote], [backup](#initial-state).
3. **Enable standby again:** `write_standby_config` creates `standby.signal` and rewrites `pg_raft.conf`. `primary_conninfo` points to **its own local `WalSenderServer` Unix socket**, not the new remote PG primary. After attaching capture and enabling follower tracker mode, the daemon starts PG and waits for readiness; recovery uses local WAL and the native walreceiver gets continuation from the daemon. `needs_restart_` is cleared after successful startup. [Config][role-config], [start][role-rejoin].

### What changes in configuration and processes

| Item | After promotion to primary | On return to standby |
| --- | --- | --- |
| `standby.signal` | Removed by PG itself when recovery ends | Created by the daemon before PG starts |
| `pg_raft.conf` / `primary_conninfo` | Promotion need not remove the config; the address does not make a running primary receive WAL | Config rewritten; the source is the local C++ sender |
| `recovery_target_timeline` / `restart_after_crash` | Configured `latest` / `off` do not replace promotion | Written again as `latest` / `off` |
| Native PG walreceiver | Stopped by PG itself on recovery exit | Started by native standby/recovery for streaming |
| `SyncAcker` and PG walsender for quorum waiting | Connection created only for FUSE + `sync_rep`; `synchronous_standby_names='pg_raft'` is configured beforehand | Former primary's acker disabled; walreceiver is a different process/channel |

The overall role-transition mechanism is shared by all [four capture/wait modes](commit-barrier-analysis.md#four-modes). At startup Node also configures PG as a standby first; winning a Raft election does not replace subsequent PG promotion. Table sources: [initial startup][role-start], [configuration][role-config], [promotion][role-promote-end], [native exit][role-native-finish], [signal removal][role-native-signal].

**Evidence boundary:** role/configuration transitions are traced, but complete PGDATA repair is not proven. Replacing WAL does not undo changed heap/index/transaction-status pages. Controlled handover and wiped-member return passed the [lifecycle scenarios](experiments/lifecycle/README.md); power loss and all divergent states remain separate checks. Old-PG fencing starts upon processing a local event; network unavailability alone does not establish immediate shutdown of the former primary.

## Failure schedules and serving boundary

Leadership loss fences tracker and kills PG; promotion waits for the local standby to flush through the selected WAL and for the new timeline to commit; it then attempts a checkpoint before traffic, but a checkpoint failure is only logged. Rejoin rebuilds pg_wal; if redo predates retained WAL it restores backup. No pg_rewind call is established in this path. Derived test schedule: sync_rep returns local flush; delay quorum; force checkpoint; lose leadership; rebuild only WAL and restart. Whether divergent heap/index/pg_xact survive must be tested: WAL replacement alone is not page undo. fsync-gated mode needs its own buffer-pressure test. A lost SQL COMMIT reply stays ambiguous; proxy disconnects main-port bridges on primary change, with no durable request/result deduplication or SQL ReadIndex.

Sources: [src/node/node.cc:496–514](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [src/node/node.cc:620–740](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740), [src/node/node.cc:805–849](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849), [src/proxy/proxy.cc:440–457](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457).

<a id="client-failover"></a>

## Client: endpoint, waits and session boundaries

**The proxy is a TCP relay, not a pooler or a SQL-session migration service.** On the main port it selects the single HA connection reporting leader+serving (`0x3`); zero or multiple serving nodes means no route. `serving` is published after PG promotion, so winning the Raft election alone does not enable client traffic. [Tracker][life-tracker], [status][life-status], [promotion](project-overview.md#from-raft-leader-to-pg-primary-and-back).

| Scenario | Implementation behavior | Client observation / responsibility |
| --- | --- | --- |
| New connection with no ready primary | TCP is accepted; startup/bytes are held until routing; `failover_window` defaults to 30 s, then the socket closes | A wait window for a new connection, not migration of an existing one or a failover SLA; the driver's timeout may expire first |
| Primary change for an existing main-port connection | Client/upstream pair closes; the session is not attached to the new PG | The client reconnects and decides whether to retry |
| DNS/connect failure for the selected PG | Connection closes; `connect_timeout` defaults to 5 s | The proxy does not automatically retry this request on another backend |
| Port `proxy_pg_port+1+i` | Direct route to `servers[i]` regardless of role; the primary-change callback does not close these pairs | Not an HA endpoint. PG itself can close the connection during shutdown/promotion transitions |
| Proxy failure | No socket/session migration protocol is implemented | Proxy HA and choosing an alternate endpoint are separate deployment tasks |

Asio uses `Bridge`; Linux defaults to epoll and also supports io_uring. New-client holding, deadlines and old primary-port pair closure were traced for all three; the upstream `proxy_test` exercised these branches with real Raft and echo backends. [Options/ports][life-options], [Asio routing][life-route], [Asio close][life-close], [epoll][life-epoll], [uring][life-uring], [test][life-proxy-test].

The proxy forwards protocol bytes and does not create an SQL ErrorResponse when closing its own socket. Thus no single server SQLSTATE can be promised: the error depends on the failure point, PG reply and driver. In the executed libpq18.7 scenario, the old connection returned `PGRES_FATAL_ERROR`, `CONNECTION_BAD` and no SQLSTATE; reconnecting through the same endpoint succeeded. The acknowledged row survived and the uncommitted row was absent; the session GUC, temp table and prepared statement were absent in the new session. This is one controlled handover, not all drivers/networks. [Probe and results](experiments/lifecycle/README.md#libpq-observation).

**An unknown COMMIT outcome is separate:** if an entry commits but the reply is lost, disconnection does not establish rollback. The relay has no SQL/request-ID analysis, result journal or automatic safe retry. A session TCP proxy does not implement the deduplication from Raft §8; the uncommitted-transaction experiment does not stand in for that scenario.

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
| Snapshot → metadata/install → backup | Retry/election exclusion established; normal PGDATA restore checked; interrupted installation untested|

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

2026-12-21 addition: six further upstream cases passed (three proxy engines, `needs_backup`, backup, recovery), along with a custom libpq scenario. [Artifacts and limits](experiments/lifecycle/README.md) distinguish echo backends from real PG, default sync flags from both flags enabled.

### Remaining questions for this implementation

| Priority / question | What remains to establish | Discriminating check |
| --- | --- | --- |
| P0 / 1 | Whether all permanent write paths are protected before quorum, and how already changed PGDATA is repaired | Delay quorum, create buffer pressure/checkpoint, lose leadership and verify heap/index/transaction status after rejoin separately for fsync and sync_rep |
| P0 / 1, 3 | Whether history and the installed copy survive power loss / interrupted restore | Stop at ledger metadata/install, PGDATA copy and `restored_backup` boundaries; restart and verify pages, term/vote and committed transactions |
| P1 / 2 | Application behavior under network failures and a lost COMMIT reply | A separate “commit accepted, reply not delivered” scenario and selected-driver checks; missing request/result dedup is already established |
| P1 / 3 | Handling of a backup from the same DB but incompatible timeline history | Supply such a copy under controlled conditions; verify recovery rejection and absence of premature serving |

Question 4's research gap is closed with a negative answer: dynamic reconfiguration is absent. Question 5's source/transport/local replay mechanisms are covered; remaining durability checks are listed under Question 1. The shared five-question framework needs no change.

[Brief dossier and previously checked sources](README.md).

Native PG comparison: the [PG17.6 SyncRep experiment](../experiments/native-syncrep-boundaries.md) distinguishes ProcArray wait, standby replay, cancellation and restart. This is a separate coordinator experiment on stock PG, not a test of this integration or its PG revision.

[life-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.cc#L66-L134
[life-main]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_node.cc#L13-L49
[life-members]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L9-L46
[life-quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L43
[life-peers]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/peer_connection_mgr.cc#L6-L25
[life-rpc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_types.h#L175-L203
[life-client-api]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/client_types.h#L13-L65
[life-commands]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L67-L94
[life-election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L555-L590
[life-restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L282-L309
[life-needs-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_needs_backup_test.cc#L1-L62
[life-handover]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1026-L1032
[life-step-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1509-L1529
[life-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[life-status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server_connection.h#L33-L37
[life-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L7-L39
[life-route]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[life-close]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L148-L184
[life-epoll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/epoll_relay.cc#L312-L371
[life-uring]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/uring_relay.cc#L449-L480
[life-proxy-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L111-L278
[life-init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108
[life-producer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1040
[life-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L431
[life-store-put]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L129-L155
[life-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[life-pg-copy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[life-store-get]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L223-L237
[life-provider]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L217-L225
[life-retention]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L223-L245
[life-keep]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L95-L99
[life-retry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L963-L973
[life-snapshot-send]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_peer_connection.cc#L121-L166
[life-install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869
[life-restart]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L517-L566
[life-request-election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1172-L1195
[role-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L130-L157
[role-noop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L641
[role-full]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L984-L1022
[role-observer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L145-L166
[role-loop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L592-L614
[role-follower]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L540
[role-term]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L656-L680
[role-events]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L487-L514
[role-demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[role-poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L867-L888
[role-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[role-unclean]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L294-L304
[role-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L690
[role-pg-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L271-L281
[role-promote-end]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L690-L740
[role-pg-kill]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L254-L265
[role-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[role-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L321-L360
[role-native-finish]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1491-L1533
[role-native-signal]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5980-L6006
