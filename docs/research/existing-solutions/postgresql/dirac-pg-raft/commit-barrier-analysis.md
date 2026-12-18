# dirac/pg-raft: the Raft commit barrier and PostgreSQL WAL

English | [Русский](commit-barrier-analysis.ru.md)

Reviewed 2026-12-18. Dirac revision: `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Native callers were checked against PostgreSQL **18.7**, selected by the project's [build script][pg-build]. Protocol baseline: [Raft paper](../../../../../raft.pdf), Figure 2, §§5.3–5.4 and §7. This is a review of one revision, not a correctness certificate for Raft or every SQL/recovery path.

## 1. Direct answer

**The barrier resides in the external `RaftServer`; PostgreSQL observes it through two different interfaces.**

- **Standby:** majority ACKs → `commit_idx_` → ordered `apply_entries` → materialized WAL bytes in `raft/wal` → `Node::on_applied` → local sender limit → native PostgreSQL walreceiver/recovery. The uncommitted ledger suffix is not served through this path. [Commit/apply][commit], [Node][node-apply], [sender][sender].
- **Primary, `commit_wait=fsync`:** a `FlushOp` gets a Raft index. Its callback runs after that entry commits and is applied by Raft, completing the pending PostgreSQL WAL flush. This permits a flush to finish; it does not permit SQL execution to begin. [Tracker][tracker], [FUSE fsync][fuse-segment], [hooks][hook].
- **Primary, `commit_wait=sync_rep`:** flush returns after local append. Committed WAL progress subsequently releases native SyncRep via `SyncAcker` in FUSE mode, or a custom commit hook. Here, WAL-before-data no longer implies consensus-before-data. [Tracker][tracker], [SyncAcker][acker], [patch][patch].

**Raft apply here materializes WAL and advances the external daemon's state. It is not PostgreSQL redo.** The sender's network barrier does not automatically constrain WAL found by recovery in local `pg_wal`, a backup, or an archive. Those paths require separate checks. [Apply][commit], [native recovery][native-recovery].

## 2. Positions: what actually advances

Raft indexes identify entries and have inclusive boundaries: `applied_idx ≤ commit_idx ≤ ledger.last_index`. `commit_idx` is local knowledge; followers learn the cluster's committed prefix with a delay. A WAL LSN is a byte address: write ranges are `[offset, offset + size)`, and an end position points to the next byte. A Raft term, PG timeline and LSN are not interchangeable. [Raft state][state], [commit][commit], [WAL commands][commands].

| Position / state | Owner and advancement condition | What it does not establish |
| --- | --- | --- |
| Ledger end, `(index, term)` | `Ledger::append/append_records`: verifiable records containing a payload copy have been added | Commitment, majority disk sync, or PG replay |
| `Ledger::durable_idx`, `synced_idx` | Local ledger; semantics depend on `leader_sync`, `follower_sync`, `no_sync` | The name `durable` alone does not prove a disk sync |
| `commit_idx_` | Leader: majority match indexes and a current-term entry; follower: `min(leaderCommit, matchedLast)` | Every follower knowing the boundary or performing PG redo |
| `state_.log_idx`, `applied_idx_` | `apply_entries`: derived WAL written and state updated | These files already being fsynced, or PostgreSQL having replayed them |
| `state.wal_end` | Maximum applied Write/Flush payload end `(timeline, segment LSN + offset + size)` | A complete PG record boundary, SQL commit, or gap-free coverage without further conditions |
| `state.flushed_lsn` | Maximum PG flush position carried by an **applied Raft entry** | Equality to `wal_end` or an independent Raft index |
| PG primary: insert / write / flush | WAL buffers; `XLogWrite`; `XLogFlush` and its settings/interception | With `sync_rep`, a PG flush does not yet imply Raft commit |
| PG standby: write / flush / replay | Walreceiver writes/reports flush; recovery applies records | Receipt, flush and replay are distinct events |
| SQL COMMIT / MVCC / client reply | Commit record, transaction status, ProcArray removal, protocol command completion | Commit-record bytes do not equal visibility; a lost reply does not imply rollback |

Table evidence: [ledger writes][ledger-write], [sync][ledger-sync], [ACK][follower-ack], [commit/apply][commit], [RaftState::apply][state], [poll][poll], [PG transaction commit][native-commit], [walreceiver][native-receiver].

### Mapping a Raft index to WAL

`WalCommand` carries a segment identity and a byte-range `WriteOp`/`FlushOp`; `TimelineOp` carries history. No-ops/ticks and `flushed_lsn` updates can have no WAL payload at all. The tracker merges pending ranges and appends them at the `write_op_bytes` threshold or a flush. The ledger owns a payload copy before `exec` returns. Thus **one Raft entry is neither one SQL transaction nor one PG WAL record**. [Commands][commands], [exec][exec], [tracker][tracker].

FUSE walks page headers and record lengths, permits record fragments, and republishes changed portions of previously walked ranges; it does not validate PG record CRCs. The hook passes coordinates of newly valid bytes after native write; the daemon reads them from `pg/pg_wal` through mmap. [FUSE parser/write][fuse-parser], [patch][patch], [hook receiver][hook-server].

`wal_end` can lead the polled `flushed_lsn`: the primary has completed a committed flush, but SQL polling has not yet carried the new PG flush LSN in another Raft entry. In `sync_rep`, polling can instead see a local flush before consensus; that metadata entry must also commit through Raft. `RaftState::apply` takes maxima: **it neither verifies complete byte coverage nor clamps `flushed_lsn` to `wal_end`**. The mapping relies on complete capture and WAL operation ordering; a maximum by itself does not prove coverage. [Poll][poll], [tracker carry][tracker-carry], [state][state].

### Three representations of the log

- `raft/ledger`: authoritative Raft records containing index/term, operation and an owned WAL payload copy.
- `raft/wal`: a PG-segment-readable projection of applied records; an older bootstrap/backup prefix can also be seeded from backup.
- `pg/pg_wal`: PostgreSQL's native working WAL files; they can hold a speculative primary suffix, while a standby populates them through walreceiver.

These are not three independent commitment decisions. Raft agrees on the ledger; materialization and PG replay follow. No new term field is added to every PG WAL record. [Exec][exec], [materialization][wal-materialize], [directories][node-dirs], [restore][restore].

## 3. From ACKs to Raft commit

1. `exec` checks leadership, appends an entry **in that leadership's term**, copies WAL, registers its handler and initiates AppendEntries. This is not yet a successful PG flush. [Exec][exec].
2. A follower checks the term, predecessor and records (CRC, indexes, terms, chain). It replaces a conflicting uncommitted suffix; the path disallows append over its known committed prefix. It returns `success=true, idx=matchedLast`. With `follower_sync=true`, synchronous writes precede ACK, with an additional `Ledger::sync` if `synced_idx` is insufficient. ACK **does not wait for Raft apply or PG redo**. [ACK][follower-ack], [append/truncate][ledger-append].
3. The leader updates the responding peer's match index and its own index from `ledger.durable_idx()`. `MatchIndexes::commit_index` selects an index reached by at least `floor(N/2)+1` nodes. A majority is sufficient; it need not wait for every PG standby. [Quorum][match], [index selection][match-algo], [update_match_index][commit].
4. Counting copies can advance commitment only to an entry whose `term == leadership_term`. Election appends a current-term no-op; committing it commits the entire preceding prefix. Until the ledger end is acknowledged, this project remains a candidate with enough votes, then declares full leadership. This implements the §5.4.2 restriction. [No-op][election], [commit][commit], [leadership completion][full-leader].
5. `apply_entries` walks the committed prefix in order, `pwrite`s `raft/wal`, updates state/history, calls the observer, then the entry handler. Followers invoke apply from their periodic loop, separately from sending ACK. [Apply][commit], [materializing pwrite][wal-materialize], [periodic][periodic].

### OS receipt and a stable ACK are different modes

| Setting | Meaning of a counted copy |
| --- | --- |
| `leader_sync=false` | Leader-side `durable_idx` advances when records are written, without mandatory sync; the field name overstates this guarantee |
| `leader_sync=true` | The local copy counts after sync; a durable callback recomputes commitment |
| `follower_sync=false` | Success ACK does not require syncing those records |
| `follower_sync=true` | Ledger sync through the acknowledged index is required before ACK |
| `no_sync=true` | Testing mode; sync and some durable metadata operations are disabled |

Both sync flags **default to false** in production configuration. Background sync, roughly once a second, cannot turn an earlier ACK into a proven stable-storage ACK. Raft Figure 2's persistent-log-before-response requirement needs both flags on the relevant members and functioning storage. This is necessary, not a sufficient proof of the complete integration. Term/vote persistence separately uses a checked file, fsync, rename and directory sync unless `no_sync` is enabled. [Defaults][durability], [write accounting][ledger-write], [sync loop][ledger-sync], [term/vote][termfile].

Write/sync errors set a sticky ledger error. `RaftServer::value` aborts on such an error, preventing a success ACK. Background sync failure prevents subsequent successful writes but cannot repair ACKs already sent. A daemon abort also does not execute `Node::on_stepped_down`; whole-process failure needs a separate fencing test. [Ledger errors][ledger-errors], [fatal path][fatal], [process spawn][process].

## 4. Standby: where WAL is held back

| Transition | State / permission | Constraint and failure behavior |
| --- | --- | --- |
| Raft ingress → ledger | AppendEntries with a verified predecessor/payload | No match: failure; IO failure: abort without success ACK |
| Ledger → committed prefix | Follower learns `leaderCommit`, limited to matchedLast | The uncommitted suffix stays in the ledger, not materialized by this apply path |
| Commit → `raft/wal` | Periodic `apply_entries`, `idx ≤ commit_idx` | `pwrite` precedes the observer; IO failure prevents normal sender advancement |
| Applied state → Node | `on_applied(state)` | `committed_ = state.flushed_lsn`, not the raw ledger end |
| Node → local sender | `advance(committed_)` | `send_wal` reads up to `min(committed_limit, timelineEnd)`; unknown history prevents advancement, a missing file stops sending |
| Sender → PG walreceiver | Native physical replication protocol over a local Unix socket | Reads `raft/wal`, not the primary's speculative `pg/pg_wal` |
| Walreceiver → recovery | Native write/flush, wakeup, record reading | Streaming recovery waits for native flushedUpto; PG applies complete valid records. This is PG replay, not Raft apply |

The chain is established by [ACK][follower-ack], [apply][commit], [Node/sender wiring][node-start], [Node callback][node-apply], [sender limit][sender], [native receiver][native-receiver], [stream recovery][native-stream], [complete-record CRC][native-reader], [redo/replay position][native-redo]. On the ordinary streaming path, replay remains behind the permitted sender range. Promotion additionally advances senders to the **applied `wal_end`** to avoid SQL polling lag; this is still the Raft-applied prefix. [Promotion][node-promote].

**Local PG WAL synchronization differs:** specialized FUSE follower fsync completes without local msync/fsync. In hook mode, the native walreceiver calls `issue_xlog_fsync` directly, bypassing the primary-only patch in `XLogWrite`; with default fdatasync it does sync its local WAL. The primary hook-flush description must not be generalized to standby. [Tracker][tracker], [walreceiver][native-receiver], [native fsync][native-issue-sync], [patch][patch].

**Three separate roles:** the daemon's `WalSenderServer` serves committed WAL to the local standby. The primary's native PG walsender serves `SyncAcker`. `SyncAcker` is a synthetic native replication receiver: it reports `min(Raft-applied wal_end, received-from-native-walsender)` as write/flush/**apply**. This feedback is not actual redo on another PG node; `remote_apply` here does not provide the usual assurance that a remote PG has replayed the transaction. [Wiring][node-start], [acker][acker], [acker creation][node-promote-end].

The native FUSE/sync_rep completion chain reaches the backend: `ProcessStandbyReplyMessage` reads write/flush/apply feedback and calls `SyncRepReleaseWaiters`. It updates permitted LSNs; `SyncRepWakeQueue` removes a backend when `waitLSN ≤ confirmedLSN`, sets `SYNC_REP_WAIT_COMPLETE` and wakes its latch. This connects the synthetic ACK to returning from `SyncRepWaitForLSN`, rather than merely updating statistics. [Walsender caller][native-reply], [release][native-release], [wake][native-wake].

### Paths outside the sender's control

- **Local `pg_wal`:** recovery can read it without consulting the sender. In FUSE mode it is backed by `pg/pg_wal`; in hook mode `data/pg_wal` links there. A primary can leave uncommitted bytes there. [Attach][attach], [native source selection][native-recovery].
- **Restart/rejoin:** the node sets `restart_after_crash=off` to prevent autonomous PG crash restart on speculative WAL. Managed restart rebuilds WAL; a persistent `running` marker triggers rebuild after an unclean run. Clean shutdown removes the marker. This is supervision, not a filter within native redo. [Config][node-config], [start][node-start-repair], [rejoin][node-rejoin], [shutdown][shutdown].
- **Backup:** restore populates PGDATA and `pg/pg_wal`; missing segment/history files can also be seeded into `raft/wal` from backup. Therefore, “every `raft/wal` byte originates only in apply_entries” is false during bootstrap/restore. The backup's shared history is another trust assumption. A temporary primary creates the initial backup; subsequent backups come from a working standby through native backup/verify. [Bootstrap][bootstrap], [restore][restore], [backup production][backup].
- **Archive/external sources:** native recovery supports archive/local/stream. `write_standby_config` sets local primary_conninfo/latest timeline but does not remove every alternative recovery setting from restored configuration; bootstrap accepts `config.pg_config`. No proven barrier covers an external `restore_command`, manually copied WAL, or bypassing the node supervisor. Such sources must be restricted to the same committed history. [Config][node-config], [bootstrap][bootstrap], [native recovery][native-recovery].

## 5. Primary: what is constrained and what has already happened

Native chain for an ordinary WAL-logged PostgreSQL 18.7 commit:

```text
SQL changes shared pages and generates WAL
→ commit record → XLogFlush(commitEnd)
→ transaction status committed
→ SyncRepWaitForLSN(commitEnd)
→ ProcArrayEndTransaction → command completion / client reply
```

Heap insertion actually changes/marks a page dirty before inserting its WAL record; the primary does not wait for consensus before SQL execution. For an ordinary synchronous commit, `RecordTransactionCommit` flushes before `TransactionIdCommitTree`, then waits for SyncRep after that status update but before XID removal from ProcArray. Thus a normal SyncRep wait still hides the row from a **fresh ordinary primary snapshot**, even though transaction status is committed. This is not physical rollback or protection of every special visibility path. [Heap insert][native-heap], [commit caller][native-commit], [ProcArray cleanup][native-procarray].

| PG action | `commit_wait=fsync`, where flush is actually intercepted | `commit_wait=sync_rep` |
| --- | --- | --- |
| Shared-page modification | Allowed before quorum | Allowed before quorum |
| Ordinary permanent-buffer write | `FlushBuffer → XLogFlush(pageLSN)` holds it behind the Raft flush barrier | Local flush may have returned; writing the page before quorum is allowed |
| WAL flush completion | After commitment and apply of its Raft entry | After local append, before quorum |
| Ordinary primary MVCC visibility | Normal synchronous commit cannot pass the flush before quorum | Normal commit remains in ProcArray until SyncRep/custom hook releases it; settings/native cancellation can bypass this |
| Successful SQL commit reply | Follows the relevant wait under appropriate settings | Follows the separate commit wait unless bypassed |

The page-write dependency is established for [FlushBuffer][native-buf], which calls `XLogFlush` before `smgrwrite`. It does not automatically cover all DDL/filesystem/SLRU/2PC paths, unlogged/temp relations or external SQL effects. An ordinary `DataRow`, for example `RETURNING` output, is also not a COMMIT acknowledgement. Those paths have not received a complete audit.

**Meaning of the adaptation:** the Raft state machine maintains committed WAL, while the PG primary produces it using speculative state. Modifying a page in memory before quorum does not itself prove a Raft violation. The integration must prove that an uncommitted outcome cannot be acknowledged/exposed contrary to its contract and that PGDATA can recover after a history change. The fsync mode uses native WAL-before-data to constrain ordinary page writes; sync_rep retains a separate commit wait, creating a stronger repair obligation.

## 6. Four capture / commit-wait combinations

| Mode | Wait point and completion source | State when successfully released | Failure / cancellation / role |
| --- | --- | --- | --- |
| **FUSE + fsync** | `op_fsync → WalFuseSegment::fsync → tracker.async_fsync`; the future waits for the Raft handler | FlushOp committed and applied by the daemon; WAL materialized, PG redo unnecessary | Non-leader/fenced yields fsync error; native WAL sync failure causes PANIC. All signal/FUSE-interrupt behavior remains untested |
| **FUSE + sync_rep** | FUSE flush finishes after append; SQL waits in native SyncRep. `on_applied → SyncAcker → native walsender feedback` releases it | Reported LSN covered by Raft-applied WAL and received by SyncAcker through the native stream; synthetic feedback | Native cancel/terminate can end the wait before quorum. Stepdown stops the acker and kills PG |
| **Hooks + fsync** | Patch invokes `wal_flush_hook → F request → async_fsync`; daemon reply releases blocking recv | Same committed/applied entry; hook returns true and skips native local fsync | Error/negative reply causes PANIC; `F` is not blindly retried. Tested cancel does not release the socket wait |
| **Hooks + sync_rep** | F acknowledges append; `SyncRepWaitForLSN → C request → async_commit(commitEnd)` waits for committed_end | A successful Write/FlushOp callback covered the LSN; does not wait for PG redo | Tracker epoch change fails waits with no-consensus → PANIC. Tested cancel does not release C; `local/off` do not call C |

Evidence: [FUSE handlers][fuse], [FUSE wait][fuse-segment], [tracker][tracker], [epoch / commit waits][tracker-carry], [acker][acker], [module][hook], [Unix server][hook-server], [PG patch][patch], [native cancel][native-cancel]. Without quorum a wait can last indefinitely: that is not success or a bounded-availability guarantee.

### Settings and interception reachability

- **Project defaults:** `fdatasync`, `wal_recycle=off`, `wal_init_zero=off`, `fsync=on`, `synchronous_commit=on`. `PgInstance::write_config` permits overrides; session-level `synchronous_commit` changes the contract too. [Defaults/merge][pg-defaults].
- **`synchronous_commit=off`:** per-transaction flush/SyncRep can be skipped; an early SQL reply is not a Raft ACK. **`local`:** retains local flush but does not enable SyncRep/custom C. Thus `local` retains the flush barrier in fsync mode but bypasses the separate commit wait in `sync_rep`. The macro also requires `max_wal_senders>0`. [Native commit][native-commit], [SyncRepRequested][native-syncrep-macro].
- **FUSE + `fsync=off`:** native sync may never reach FUSE; fsync-mode guarantees no longer follow. **FUSE + `open_sync/open_datasync`:** PG relies on open/write flags instead of explicit sync. `WalFuseOps::op_open` sets `direct_io=1`, the backing mapping uses plain `O_RDWR`, and write does not wait for quorum. On the tested Linux mount, `O_SYNC/O_DSYNC` writes did not call tracker fsync. These methods are not an equivalent barrier-preserving replacement for `fdatasync`. [Native sync][native-sync], [open flags][native-open], [FUSE][fuse], [mapping][mapping]; executed check in §9.
- **Hooks:** the patch invokes its flush hook **before** choosing/skipping native sync methods. Consequently F is reached even with `open_datasync`; this was tested. This does not establish support for arbitrary unsafe GUC combinations, crash durability or asynchronous commit. [Patch][patch], [module][hook].
- **FUSE `op_flush` is not fsync:** it returns 0 for a specialized WAL handle. Inherited passthrough `op_create` does not create such a handle. However, normal PG18.7 `XLogFileInitInternal` creates `xlogtemp`, closes/installs it and **reopens its final name**; that open attaches capture. Renaming an open passthrough handle does not reclassify it. Renaming `.history` separately publishes TimelineOp. [FUSE handlers][fuse], [create][create], [rename][rename], [native initialization/reopen][native-init].

## 7. Barrier sequence

```mermaid
sequenceDiagram
    participant PG as PostgreSQL primary
    participant T as Capture / NodeWalTracker
    participant A as SyncAcker (FUSE + sync_rep)
    participant R as RaftServer leader
    participant F as Raft followers
    participant S as Local sender on follower
    participant ST as PostgreSQL standby
    PG->>PG: SQL modifies pages, generates WAL
    PG->>T: write ranges, flush request
    T->>R: append WriteOp / FlushOp + payload
    R->>F: AppendEntries
    F-->>R: matched index (disk sync only if configured)
    R->>R: majority + current term => commit_idx
    R->>R: ordered apply => raft/wal + state
    alt commit_wait = fsync
        R-->>T: entry handler succeeds after apply
        T-->>PG: complete WAL flush
    else hooks + sync_rep
        Note over PG,T: local flush returned, PG waits on C(commitEnd)
        R-->>T: entry handler advances committed_end
        T-->>PG: C response releases the commit wait
    else FUSE + sync_rep
        Note over PG,A: local flush returned, PG waits in native SyncRep
        R-->>A: Node.on_applied calls ack(wal_end)
        Note over PG,A: Acker also receives the native PG WAL stream
        A-->>PG: bounded feedback to native walsender releases SyncRep
    end
    Note over R,F: later RPC conveys leaderCommit
    F->>F: commit => apply => raft/wal
    F->>S: on_applied advances state.flushed_lsn
    S->>ST: only permitted WAL bytes
    ST->>ST: native write / flush / redo
```

These are two independent effects of the same consensus decision. A successful primary reply does not require every PG standby to have replayed it. The diagram omits metadata-only polling entries, backups and local recovery sources, discussed above.

## 8. Leadership changes, restart and physical state

**Loss of role:** a higher term makes Raft a follower; pending entry handlers receive not-leader. `Node::on_stepped_down` immediately fences the tracker, resets custom commit waits, disables the acker, sends SIGSTOP to the postmaster and SIGKILL to its children/the postmaster. This is local fencing upon a processed event, not proof covering every process pause, daemon abort or direct read from an old primary. [Role transition][role], [Node fencing][fencing], [kill][kill].

**Promotion:** after the new current-term no-op and commitment through the ledger end, Node advances senders to applied `wal_end`, waiting for **reported standby flush**, not an explicit PG replay index. It installs committed history, enables tracker leader mode, invokes PG promotion, waits for recovery exit and commitment of the new timeline. Before serving, it attempts `CHECKPOINT`; failure **only logs a warning**. FUSE/sync_rep starts the acker before `serving=true`. New sender connections initially receive `committed_` (=flushed_lsn), whereas `advance_senders(wal_end)` updates existing senders; a reconnect during this interval needs an availability test. [Full leader][full-leader], [promotion][node-promote], [promotion completion][node-promote-end], [sender registration][node-start].

**Raft restart:** meta stores checkpoint state, not every new commit index. `checkpoint()` syncs dirty materialized files before saving state; compaction retains entries needed for reapply. `start()` sets `commit_idx = applied_idx = saved state.log_idx`; later ledger records are not declared committed merely because they exist. A new leaderCommit or current-term entry re-establishes commitment and application of the suffix. Term/vote persist separately. [Checkpoint][checkpoint], [meta snapshot][metadata], [start][raft-start], [compaction][compaction].

**PG restart:** rebuild replaces existing segment files from `raft/wal`, removes surplus suffix/history/hidden/temp files, retains what it considers compacted old WAL, and reconstructs the first segment's prefix on a new timeline from ancestors or the old PG copy. This reconstructs WAL under trusted-history assumptions; it does not undo pages. Missing required redo WAL or a failed ordinary restart can trigger backup restore. The reviewed rejoin path does not call `pg_rewind`. [Rebuild][rebuild], [restart][node-rejoin], [fallback][demote].

**Unclosed obligation:** in `sync_rep`, ordinary permanent pages can reach disk before quorum, confirmed by the PG caller probe with delayed C. Rebuild does not restore heap/index/pg_xact/pg_control. It is not proven to repair this state; restoring after a failed startup does not cover PG starting successfully with an undetected divergence. Data corruption in a complete Dirac failover has not been reproduced. The fsync mode gives ordinary FlushBuffer a stronger constraint, but not every PGDATA write path has been audited. [Native buffer flush][native-buf], [tracker][tracker], [rebuild][rebuild], [fallback][demote].

**Snapshot/backup:** InstallSnapshot transfers the first retained ledger file and its header state, verifies/syncs the install file, saves pending-install meta, replaces the ledger and sets `needs_backup`. Restart completes unfinished ledger installation. The callback stops PG and schedules separate physical backup restore; the snapshot is not an atomic PGDATA image. `needs_backup` inhibits self-candidacy, not every received/voting RPC. Restore replaces contents of the original PGDATA directory in place; `restored_backup` checks segment coverage, not a complete cryptographic certificate of state equality at a Raft index. [Install][install], [install-file validation][install-check], [callback/restore scheduling][install-callback], [ledger open][ledger-open], [restore][restore], [PGDATA restore][pg-restore], [coverage][restored], [candidate restriction][pre-vote].

**Another durability boundary:** checkpoint syncs new WAL files, but no mandatory `raft/wal` directory sync was found along the reviewed `wal_file → checkpoint` path before durable meta. Losing a directory entry on power loss while retaining applied-checkpoint metadata is a derived fault scenario. The successful rematerialization test deletes **both WAL and meta**, so does not cover it. This is not an observed data loss. [Creation][wal-file], [checkpoint][checkpoint], [rematerialize test][rematerialize-test].

## 9. Executed checks and proof boundaries

Builds/test environments are in the external research-cache; the pinned source checkout was not modified. The PostgreSQL 18.7 tarball was verified against SHA256 `19c2dc7d8520e10532d082b43c36c4d2dcc6cd9e40506c6f598e7338f84bbde7`; native tag commit: `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. Both project PG patches were applied in a separate copy; PG and original `pg_raft_wal` were built there. C++ dependencies included project-checksummed Boost 1.90.0/cxxopts/toml and local FUSE/liburing packages; prefix/search paths changed only in the build-copy. GCC13 rejected `#pragma once` in the PCH main file under `-Werror`; only `-Werror` was removed in the build-copy, without implementation-source fixes.

| Check | Executed result | Boundary |
| --- | --- | --- |
| Upstream `node_test::steady_state` | **All four modes passed**: three nodes, writes through the proxy, 800 rows before leadership transfer and 1200 after, replay/row-count convergence | Actual PG18.7, FUSE or hooks; orderly role transfer, default ledger sync flags; not power loss/speculative-page repair. [Test][node-test] |
| Upstream component tests | **56 cases passed**: ledger 23, rematerialization 1, tracker 7, rebuild 5, FUSE ops 20 | Ensemble tests use `no_sync=true`; not a power-loss check |
| Additional actual Raft + tracker probe | With both followers stopped, fsync stayed pending and no segment was materialized; closing the leader failed it. In sync_rep, local flush returned but commit wait stayed pending, then failed on fencing | In-process Raft, without PostgreSQL; tests waiting, not disk durability |
| Real FUSE mount | Existing WAL: `O_SYNC/O_DSYNC` write caused 0 tracker fsyncs, explicit fsync caused 1. Creating the final name used passthrough; temp-close-rename-reopen enabled capture | Actual FUSE/WalFuseOps with a recording tracker, no Raft/SQL |
| Actual PG18.7 + original hook module | F held visibility/cancellation under fdatasync/open_datasync; C held ordinary visibility/cancellation; local/off bypassed C. With C delayed, checkpoint wrote the heap page | A controllable Unix endpoint replaces Raft; its OK is test permission, not quorum |
| Native SyncRep in the same PG without loading hooks | Row hidden while waiting; checkpoint wrote the page; cancellation released the wait, warned the client and made the row visible | Tests the PG mechanism used by the project, not Dirac failover |

Upstream tests ran without implementation-source changes. The FUSE runs used the same PG build with inactive hooks; a separate stock PG binary was not built for this series.

Reproducible probes and concise results: [experiments/commit-barrier](experiments/commit-barrier/README.md). Full build/test logs remain in the cache. Planned fault scenarios below **are not reported as executed**.

## 10. Applicability and discriminating follow-up checks

For further validation of strict guarantees, the starting configuration is fixed membership, gap-free capture, `commit_wait=fsync`, default `fdatasync`, `fsync=on`, synchronous commit, both ledger sync flags true, node-managed startup/recovery and trusted backup/archive sources. The requirement for both sync flags comes from source review; the four successful node-smoke runs used their false defaults and do not validate this configuration. The remaining validation obligations follow.

| Priority | Discriminating fault scenario | Required finding |
| --- | --- | --- |
| P0 | `sync_rep`: lose quorum, write heap/index/transaction status and checkpoint, lose leadership, rejoin the old primary through the normal path | Check PGDATA, rows, indexes, pg_xact and control, not just WAL replacement; prove repair or require full restore |
| P0 | Stable flags false/true; power loss of the acknowledging majority after client ACK | Ledger and term/vote durability; process kill is insufficient |
| P0 | Power loss between new materialized WAL creation, checkpoint and meta; retain meta but lose a new directory entry | Checkpoint/rematerialization completeness and directory persistence |
| P1 | FUSE: buffer pressure, rotation/recycling, fsync/wal_sync_method matrix, DDL/SLRU/2PC | Capture completeness and native flush/page-write caller coverage; primitive probes do not replace SQL fault tests |
| P1 | Pause/abort only the daemon, partition, direct PG clients/old connections, cancel/terminate in every wait | Fencing/visibility under actual failure, not just invoking the role callback |
| P1 | Crash each InstallSnapshot/PGDATA-restore step; missing/inconsistent backup/archive WAL | Compatibility of physical state, retained ledger, timelines and restart metadata |
| P2 | Sender reconnect between wal_end advance and promotion, repeated timeline changes, incomplete final record | No stall or loss of committed prefix during role change |

**Evidence status:** ordinary chains and guards are established by source; §9 results are supported by executed checks; directory persistence and speculative-page consequences are derived scenarios with open proof obligations. Power-loss behavior, complete PGDATA repair and all special SQL paths remain untested.

**Architectural result:** Dirac implements the commit barrier through **Raft index → applied WAL ranges → permitted sender LSN / PG wait completion**, rather than a new term field in every PG WAL record. That mechanism is established and useful for PGiraffe. It does not automatically supply every Raft guarantee over an arbitrary PostgreSQL configuration.

<!-- immutable-source-links -->
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L133-L273
[attach]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L803
[backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1040
[bootstrap]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L59-L108
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[commands]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L1-L142
[commit]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274
[compaction]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[create]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse_ops.cc#L194-L213
[demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[durability]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81
[election]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L639
[exec]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L228-L279
[fatal]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1587
[fencing]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[follower-ack]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L984
[full-leader]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L987-L1023
[fuse]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L60-L125
[fuse-parser]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L50-L187
[fuse-segment]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_segment.cc#L190-L227
[hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L148-L284
[hook-server]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L55-L115
[install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869
[install-callback]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L517-L566
[install-check]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1810
[kill]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L254-L264
[ledger-append]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L964-L1041
[ledger-errors]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L707-L733
[ledger-open]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L559
[ledger-sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1143-L1197
[ledger-write]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L834-L947
[mapping]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L40-L76
[match]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L43
[match-algo]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.cc#L1-L24
[metadata]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.h#L421-L436
[native-buf]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397
[native-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L271-L344
[native-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1477-L1573
[native-heap]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2140-L2260
[native-init]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L3184-L3392
[native-issue-sync]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L8732-L8805
[native-open]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L8644-L8689
[native-procarray]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2367-L2405
[native-reader]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogreader.c#L1197-L1229
[native-receiver]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L976-L1114
[native-recovery]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3813-L3847
[native-redo]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2015-L2047
[native-release]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L474-L567
[native-reply]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walsender.c#L2455-L2547
[native-stream]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3949-L3997
[native-sync]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2522-L2556
[native-syncrep-macro]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/replication/syncrep.h#L14-L25
[native-wake]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L907-L948
[node-apply]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485
[node-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[node-dirs]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L174-L186
[node-promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L708
[node-promote-end]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L709-L740
[node-rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[node-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L321-L355
[node-start-repair]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L254-L298
[node-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_test.cc#L70-L194
[patch]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L60-L221
[periodic]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L108-L146
[pg-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[pg-defaults]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L116
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L445
[poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L855-L939
[pre-vote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L560-L591
[process]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L86
[raft-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L86
[rebuild]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L193
[rematerialize-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L1-L54
[rename]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L157-L169
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L293-L309
[role]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L540
[sender]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender.cc#L567-L731
[shutdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L1045-L1110
[state]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_state.h#L5-L73
[termfile]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204
[tracker-carry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L5-L104
[wal-file]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L358-L382
[wal-materialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L385-L408
