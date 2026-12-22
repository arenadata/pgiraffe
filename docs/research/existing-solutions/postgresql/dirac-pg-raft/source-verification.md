# dirac/pg-raft: source verification of open questions

English | [Русский](source-verification.ru.md)

**Brief.** Dirac stores proposals in a separate ledger, agrees them and materializes WAL for PG. Flush waiting connects ordinary PG write/commit paths to Raft, but does not make every PGDATA write one atomic operation. Source review establishes concrete guards, persistence ordering and absent mechanisms; it does not prove universal page repair or durability of every interrupted restore.

**Basis:** 2026-12-22, Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`; PG18.7 `f5c41f6681c910b3f69951bf6fb97c6d74605d25` and the supplied WAL-hooks patch. Only source, patch and saved-result reading; no new builds, PG processes or experiments. Original checkouts and results are unchanged. Earlier-run limits remain in [barrier evidence](experiments/commit-barrier/README.md), [lifecycle](experiments/lifecycle/README.md) and [UX](experiments/user-experience/README.md). Figure 8 remains an [experiment plan](experiments.md).

**Two numbering systems.** The six [Analysis Questions](../analysis-questions.md) form the framework for studying third-party solutions. Q1–Q20 in [docs/open-questions.md](../../../../open-questions.md) are PGiraffe design questions and decisions. They are not twenty requirements Dirac must implement. Their mapping appears at the end; S01–S24 below belong only to this review.

**Statuses:** **C** — established in code; **A** — conditionally supported under stated assumptions; **N** — the corresponding mechanism is absent from the inspected path; **O** — insufficient basis for a final conclusion. Status applies to the stated proposition, not the entire project.

## Question and result register

| Question | Previous gap | Established answer | Status | Details |
| --- | --- | --- | --- | --- |
| S01. Log contents | Entry, WAL record and transaction conflated | Ledger holds operations and byte-range copies; Raft apply materializes WAL, PG redo is separate | C | [Logs](#storage) |
| S02. ACK and sync flags | Meaning of durable | Durable depends on mode; strict disk ACK needs the corresponding sync paths | C/A | [Persistence](#storage) |
| S03. Vote and partial state loss | Whether one file can be reset | Vote replacement is synced; no universal repair of arbitrarily lost files | C/N | [Persistence](#storage) |
| S04. Materialized WAL and meta | Whether checkpoint suffices | File sync → meta ordering exists; this path lacks an established mandatory directory sync for a new WAL filename | C/O | [Checkpoint](#storage) |
| S05. Compaction and rematerialization | Whether derived WAL can be deleted | GC respects checkpoint/backup/redo; full replay after arbitrary deletion is not guaranteed | A/O | [Persistence](#storage) |
| S06. Four modes | Exact wait-completion point | FUSE/hook × flush/commit wait traced separately | C | [Modes](#pg-paths) |
| S07. Waiting request after restart | SQL backend and entry treated as one state | Backend does not resume; a stable ledger suffix can survive | C/A | [Figure 8](#figure8) |
| S08. Older term and promotion | Whether a majority of an old entry suffices | Commit requires current term; PG promotion starts after full leadership | C/A | [Figure 8](#figure8) |
| S09. Ordinary pages | Whether every page is held | FlushBuffer gates BM_PERMANENT writes through pageLSN with an effective flush barrier | A | [PG paths](#pg-paths) |
| S10. pg_xact and checkpoint | Additional protection | Synchronous CLOG path relies on an earlier completed flush; checkpoint observes delay flags | C | [PG paths](#pg-paths) |
| S11. DDL and bulk | General prohibition on PGDATA writes | Direct bulk writes lack mandatory preceding XLogFlush; file lifecycle needs consideration | C/O | [PG paths](#pg-paths) |
| S12. 2PC | Callers not traced | PREPARE/COMMIT PREPARED/ROLLBACK PREPARED call flush and SyncRep; wait conditions differ by mode | C/A | [PG paths](#pg-paths) |
| S13. Former-primary return | Rebuild treated as potential undo | Rebuild repairs WAL; no universal page undo in this path | C/N | [Recovery](#recovery) |
| S14. Interrupted install/restore | Whether installation is unified | Ledger install has staged recovery; PGDATA is copied separately in place | C/A/O | [Recovery](#recovery) |
| S15. Backup compatibility | Checks during get/restore | Creation-time verify exists; restore does not compare system ID/full timeline ancestry, coverage is numeric | C/N | [Recovery](#recovery) |
| S16. Lost connectivity/daemon | Callback treated as complete fencing | Local reaction to a detected newer term exists; general independent PG stop on daemon death/pause is not established | C/O | [Client and roles](#client) |
| S17. Reads | ReadIndex/lease availability | SQL relay has no per-read quorum confirmation or lease check | N | [Client and roles](#client) |
| S18. Lost COMMIT reply | Determining outcome/retrying | Durable request/result dedup and a SQL-command outcome API were not found | N | [Client and roles](#client) |
| S19. Membership and ID | Member return conflated with add/remove | Membership is static; restoring an old ID does not change quorum | C/N | [Other questions](#operations) |
| S20. Versions and upgrade | Comment promises upgrade | Binary/sender-version selection exists; major/rolling upgrade and rollback procedures were not found | C/N | [Other questions](#operations) |
| S21. Observability | Whether all boundaries are visible | HTTP status exposes no head/commit/match indexes and proves no current quorum | C/N | [Other questions](#operations) |
| S22. Admission and cost | Whether numbers can be inferred | No dedicated uncommitted-ledger-gap limit; code alone measures neither cost nor RTO | C/O | [Other questions](#operations) |
| S23. Capture coverage and settings | Whether all GUC/paths are supported | Caller conditions established; coverage of all AM/extensions, archive and recovery paths not proved | A/O | [PG paths](#pg-paths) |
| S24. Client-test completeness | Extending earlier runs | Only the saved configuration matrix is confirmed; other drivers/runtime outcomes remain outside it | O | [Limits](#limits) |
| S25. WAL geometry | Whether arbitrary PG WAL layouts work | Main path fixes 16 MiB segments and 8 KiB WAL blocks; managed bootstrap matches them | C/A | [Compatibility](#compatibility) |
| S26. External tablespaces | Whether a PGDATA backup is complete | No external-tablespace mapping; backup/store/restore do not implement general external-data relocation | C/N/O | [Compatibility](#compatibility) |

<a id="storage"></a>

## 1. History, persistence and recovery boundaries

**Bytes on disk do not make a proposal final.** `exec()` checks leadership under usage/server locks, appends an entry of its `leadership_term` and registers a handler. Ledger copies the payload; another node receives those records. Follower checks predecessor/chain, may replace an uncommitted suffix, then replies. Leader counts local `durable_idx` and checks term when advancing commit. Apply writes WAL before callback; ordinary sender advances with `state.flushed_lsn`. [Proposal][exec], [follower append][append], [ACK][ack], [commit/apply][commit], [sender advance][node-apply]

**Disk ACK depends on configuration.** With `leader_sync=true`, local append wakes a sync thread; `fdatasync` precedes durable advancement and callback. With `follower_sync=true`, received records are written synchronously; the first batch in a new file also syncs its header and ACK performs a full ledger sync when needed. With `leader_sync=false`, `durable` can immediately mean written to the OS, not disk. `no_sync=true` is a separate test mode. Background sync does not substitute for ACK-after-stable-storage. Assumptions of the conditional conclusion: successful sync calls, correct filesystem/storage guarantees, unchanged node identities and preserved term/vote. [Record writes][records], [sync thread][sync], [creation/rotation][rotate], [settings][config]

**Term/vote and payload recover differently.** Checked state replacement checks write, file fsync, rename and parent-directory sync; `vote` persists before updating memory. `Ledger::open` scans records and opens the available suffix, whereas commit/apply start at the saved meta checkpoint. Reopening does not commit the entire suffix. A missing checked-object file can return a default object; no separate universal repair procedure covers arbitrary loss of `term`, `meta` or part of ledger with retained PGDATA. Missing required ledger files after compaction can cause startup failure. Deleting one file is not an established repair procedure. [Term/state files][checked], [ledger open][ledger-open], [tail scan][load-tail], [server start][start]

**Checkpoint and compaction have explicit ordering.** Checkpoint separates the dirty set and state under locks, syncs WAL files outside the server lock, then checks `install_gen` under lock and saves checkpoint state. Meta snapshot does not advance entry-derived positions beyond checkpoint. Compaction respects checkpoint and latest backup; GC first saves meta, then deletes ledger files, and bounds WAL by local redo floor. Meta save sequence and `drop_epoch` prevent stale work from replacing newer state/deleting a newer install's files. This conditionally supports ordering, not every filesystem failure. [Checkpoint][checkpoint], [meta snapshot][meta], [compaction][compact], [GC][gc]

**Directory persistence clarification.** `wal_file()` creates a segment with `open(O_CREAT)`/`ftruncate`, then checkpoint performs file `fdatasync` and saves `raft/meta`. This chain has no established mandatory `fsync(raft/wal)` after creating a new name. Syncing `raft`, which contains meta, does not sync its child directory `raft/wal`. Thus a portable proof that new directory entries precede durable meta remains incomplete. History files have a separate temp-write/rename path, but its directory-sync result is unchecked. This is an established ordering limit, not an observed loss. [WAL creation][wal-file], [checkpoint][checkpoint], [history][history]

**Derived does not mean arbitrarily disposable.** Saved meta permits apply to start after checkpoint, while compaction may already have removed the corresponding payload records. Recovery therefore needs consistent ledger/meta/WAL and, when necessary, backup; a remaining ledger suffix alone is insufficient. The previous rematerialization test deleted **WAL and meta**, kept ledger and used `no_sync=true`. It does not establish recovery after deleting only WAL with retained meta. [Test][rematerialize], [start][start], [compaction][compact]

<a id="pg-paths"></a>

## 2. Where waiting connects to PostgreSQL

**Ordinary logged COMMIT sequence:** COMMIT record → `XLogFlush` → `TransactionIdCommitTree` → `SyncRepWaitForLSN` → ProcArray exit → response. Creating COMMIT record is not PG commit status, SQL-command completion or Raft commit. Physical shared-page changes happened earlier. [Native commit][pg-commit], [ProcArray][pg-procarray]

| Mode | What holds the primary | Error/cancellation and limit |
| --- | --- | --- |
| FUSE + `fsync` | `op_fsync → tracker.async_fsync`; callback waits for Raft apply | Flush error; complete sync-method/FUSE-interrupt delivery not proved |
| Hooks + `fsync` | Request `F`; hook returns after the Raft callback | Error/lost reply causes PANIC; no blind local F retry |
| FUSE + `sync_rep` | Flush completes after local append; native SyncRep waits for `SyncAcker` feedback | Native cancel/terminate can end waiting without quorum; feedback capped by Raft and received LSN |
| Hooks + `sync_rep` | Flush completes locally; `sync_rep_wait_hook` waits for `C` | Blocking socket read; error causes PANIC. Invocation depends on `SyncRepRequested`; module ignores bool `commit` |

[Tracker][tracker], [module][module], [patched caller][patch-sync], [SyncAcker][acker], [native cancel][pg-cancel]. Changing tracker epoch resets custom waits; old callbacks cannot advance new leadership. An error in a waiting handler does not delete the ledger entry. [Wait state][waits], [role loss][role]

**Settings are assumptions.** `SyncRepRequested()` requires `max_wal_senders>0` and `synchronous_commit>local`. Patch calls C before native `synchronous_standby_names` checking, so an empty standby name alone does not disable C; it matters for FUSE/SyncAcker. `local/off` or zero `max_wal_senders` exclude C. Ordinary `synchronous_commit=off` can respond before flush even in fsync mode. FUSE depends on native fsync syscall; patched hook F runs inside XLogWrite's flush branch before the native-fsync decision. Effects of `fsync=off` must not be assumed identical for FUSE and hooks. The strict mode considered here retains `fsync=on`, `fdatasync`, effective preload, both ledger-sync flags and managed recovery. [Condition][pg-requested], [patch][patch-flush], [PG defaults][pg-defaults]

### Native paths: established behavior instead of a general assumption

| Path | Ordering in code | Implication for Dirac |
| --- | --- | --- |
| Ordinary permanent heap/index buffer | `FlushBuffer → XLogFlush(pageLSN) → smgrwrite` | With complete capture and an effective flush barrier, WAL covering that pageLSN is agreed before writing that page version; not an audit of every AM |
| Commit status / SLRU | Sync commit supplies `InvalidXLogRecPtr` to CLOG; async supplies commit LSN. SLRU flush checks available group LSNs only | Fsync mode's sync path relies on an already agreed flush. Sync_rep has no additional CLOG Raft gate for an already marked sync commit |
| Commit timestamp, if tracking is active | `TransactionTreeSetCommitTsData` before commit XLogFlush; dirty SLRU initialized without group LSNs | commit_ts metadata can change before flush even in fsync mode; the CLOG conclusion does not cover every SLRU |
| Checkpoint during ordinary COMMIT | Backend retains `DELAY_CHKPT_START` until XLogFlush and CLOG update return; checkpoint waits for these VXIDs | With blocked flush, checkpoint can stop before CheckPointGuts. Sync_rep clears the flag before its separate wait; this protection cannot be transferred to it |
| Physical relation truncation | `RelationTruncate`: WAL truncate → XLogFlush → smgrtruncate | Has an explicit flush barrier; one storage path, not every SQL TRUNCATE variant |
| Storage creation/deletion | File creation and pending-delete lifecycle; commit-time deletes after RecordTransactionCommit | A file can exist before final commit; catalog/transaction/subsequent cleanup determine meaning. DDL is not one page write |
| Bulk/new relation/index build | `log_newpages → XLogInsert`, then direct `smgrextend/smgrwrite`; finish registers sync or syncs relation | No mandatory preceding XLogFlush between FPI and each page write here. B-tree build/storage copy supply real callers. A general prohibition on physical writes before quorum is not established |
| PREPARE TRANSACTION | PREPARE WAL → mandatory XLogFlush → MarkAsPrepared → SyncRep(false) | Fsync wait covers PREPARE through flush; sync_rep creates local prepared-state before separate waiting |
| COMMIT PREPARED | COMMIT WAL → mandatory XLogFlush → commit tree → SyncRep(true) | Flush remains mandatory even with local/off, but is local in sync_rep and separate waiting depends on the conditions above |
| ROLLBACK PREPARED | ABORT WAL → mandatory XLogFlush → abort tree → SyncRep(false) | Same local-flush/quorum separation in sync_rep; module C ignores true/false |
| Temporary / unlogged | Some data changes are not WAL-logged; permanent unlogged init fork is handled separately | No promise to replicate temporary/unlogged contents through this WAL transport |

Evidence: [buffer write][pg-buffer], [CLOG contract][pg-clog], [status caller][pg-status], [SLRU][pg-slru], [checkpoint delay][pg-checkpoint], [delay flag][pg-commit-flag], [truncate][pg-truncate], [create storage][pg-create], [commit cleanup][pg-delete], [bulk][pg-bulk], [bulk finish][pg-bulk-finish], [FPI insertion][pg-fpi], [B-tree caller][pg-btree], [copy storage][pg-copy], [prepare][pg-prepare], [commit prepared][pg-commit-prepared], [abort prepared][pg-abort-prepared], [unlogged scope][pg-unlogged]. These are statically traced callers, not new 2PC/DDL runs.

**Separate SLRU assumption.** With active `track_commit_timestamp`, ordinary COMMIT updates commit_ts before `XLogFlush`. Its setter dirties a page; `SimpleLruInit` uses 0 LSN groups, so the common SLRU writer performs no CLOG-like `XLogFlush(max_lsn)` for it. This permits writing the metadata before quorum waiting completes when the page is evicted; it asserts neither such a write in earlier runs nor visible table divergence. [Caller][pg-ts-caller], [active guard][pg-ts-active], [dirty page][pg-ts-dirty], [SLRU init][pg-ts-init], [writer][pg-slru].

**Proof boundary.** Bulk path populates new storage; early writing of its bytes alone does not prove visible divergence. Relfilenumber, catalog and transactional cleanup matter. Likewise, unfinished SQL-transaction data can legitimately persist when its change WAL is already agreed but COMMIT is not: MVCC distinguishes a tuple's presence from committed visibility. A proof for one BM_PERMANENT page proves neither byte-identical PGDATA nor every restart outcome.

<a id="figure8"></a>

## 3. Figure 8: what follows from source without execution

**Conditional model.** Let entry `i` of term `T` contain transaction X's WAL COMMIT; this is an additional mapping for reasoning, not a property of all Raft entries. Figure 8 numbers are terms, not SQL IDs. Consider these states under fixed membership, correct vote/log-matching rules, preserved stable state, complete capture and managed PG restart. Dynamic reachability in this revision is not claimed to have been tested.

| Stage | Ledger / consensus | PostgreSQL and the waiting request |
| --- | --- | --- |
| (a) | S1/S2 have entry i, no majority | Fsync waits for F/captured flush; sync_rep has passed local PG commit stage and waits separately. Working WAL can contain COMMIT record |
| S1 crashes | With preserved local ledger, entry i can survive the process; quorum waiting does not delete it | A dead backend/socket wait does not resume. Startup with running marker rebuilds working WAL and starts standby; it does not automatically erase ledger |
| (b) | S5 gets votes and automatically appends its new-term no-op; the conflicting cell can be this no-op | If this no-op is uncommitted, S5 lacks full leadership and does not promote PG. If committed, the later election of S1 lacking it would contradict election restriction |
| (c) | Old i reaches a majority, but `entry.term != leadership_term` holds commit. New no-op exists locally without a majority | With managed return, S1 remains PG standby: promotion callback has not fired. It must not be assumed already executing new SQL as this term's primary |
| (d) | A future leader with an eligible fresher log may replace **uncommitted** i; AppendEntries repairs ledger suffix | Former primary's working WAL is rebuilt, but this does not imply automatic undo of all old pages |
| (e) | Committing current-term no-op commits the preceding prefix including i. The old incompatible proposal must no longer win election | X's WAL COMMIT now belongs to committed history and can be replayed. X can become visible after the original client disconnects: a legitimate unknown client outcome |

**Why the answer is not simply “transaction survives/disappears”.** After restart, a lost SQL session, a preserved uncommitted ledger entry and working PG WAL without its COMMIT can coexist. Only subsequent consensus finalizes the entry. Local `pg_xact`/pages in sync_rep impose a separate recovery obligation. A missing follower reply does not imply a missing copy; a missing client reply does not imply missing commit.

**Guards supporting the argument.** `make_leader()` appends current-term no-op; `update_match_index()` rejects majority-only old-term advancement. Only `commit_idx == last_entry.index` in the response path changes candidate to leader and invokes the observer; Node starts promotion from this event. `exec()` does not accept SQL-generated WAL before `is_leader()`. RequestVote compares `(lastTerm,lastIndex)`; AppendEntries checks predecessor and protects its known committed prefix. This locally supports the transitions under Raft assumptions, not a complete formal proof of the concurrent implementation. [No-op][noop], [full leadership][full], [commit][commit], [observer][node-events], [promotion][promote], [exec][exec], [vote][vote], [append][append], [ACK guard][ack]

**Lost connectivity is different.** Before S1 processes role loss, its backend may keep waiting; a missing reply alone does not invoke the callback. A processed newer term fails pending handlers and stops/rejoins PG. Ending only the daemon is not ending PG; see below. [Role loss][role], [PG reaction][node-events], [unclean restart][unclean]

<a id="recovery"></a>

## 4. What recovers and what is not checked

**Rejoin is not page undo.** `restart_as_standby` stops/reaps PG, detaches capture/mappings, selects rebuild or backup by redo coverage, writes standby configuration and starts PG. `rebuild_pg_wal` operates on WAL/history/temp files, not heap/index/pg_xact repair objects. Fallback restore handles specified WAL shortage or restart failure; it does not detect data divergence when startup succeeds. `wait_ready` checks its own postmaster and connection readiness, not PGDATA equivalence to committed history. [Rejoin][rejoin], [WAL rebuild][rebuild], [fallback][demote], [readiness][ready]

**The sync_rep assumption mismatch is established statically.** The argument “uncommitted permanent effects were not written, so rewind is unnecessary” applies only to covered flush-gated paths. In sync_rep, ordinary flush, CLOG update and some file writes precede separate quorum waiting. Generic repair therefore cannot be considered complete from WAL rebuild alone. This is absence of a general proved mechanism, not confirmed full-cluster corruption. Fsync also retains the bulk/DDL storage-lifecycle obligation. [PG paths](#pg-paths), [native commit][pg-commit], [rebuild][rebuild]

**Ledger install has recoverable intermediate stages.** Preparation validates records/file end and syncs install file/directory. Server first saves meta naming install, replaces ledger, then saves meta without install. Startup finishes the named install if its temporary file still exists; after rename it reads ordinary files using meta. Term/vote are not among deleted ledger names. This conditionally supports the intended file-operation boundaries if sync/rename meet their contract; it proves no atomic PGDATA installation. [Prepare/finish][install-files], [pending-install startup][ledger-open], [install ordering][install], [checked meta][checked]

**Physical restore is a different state transaction.** PG is stopped; store is copied to scratch; `PgInstance::restore` clears previous data-directory contents and runs `rsync -a`, then Node moves WAL and clears `needs_backup` using numeric segment coverage. No separate atomic directory switch or final durable PGDATA-tree barrier exists in this path. `write_marker` and some helpers call fsync without checking its result. Retry/rebuild can repeat the path, but do not replace a proof that every file survives interruption. [Restore][restore], [copy][pg-restore], [marker][marker], [prefix helper][rebuild-prefix]

**Creation-time verification is not restore-time validation.** Producer calls `verify_backup`, compares system identifier with source PG and runs a verification utility. `DirBackupStore::get` only copies the selected directory; Node restore does not repeat verification or compare backup system ID against previous PGDATA/ledger. `restored_backup()` compares **numeric segment LSN**, not timeline ancestry or group identity. Thus explicit rejection of incompatible history before serving is not established. Latest-backup names do not verify current contents; no automatic fallback to a known usable older image exists here. This requires a trusted separate store per cluster and consistent backup/WAL. [Producer verify][verify-backup], [get/latest][store-get], [restore][restore], [coverage][restored]

**Partial state loss.** A prior test confirmed complete wiped-member return in the previous membership; it does not cover arbitrary “meta remains, WAL/ledger/term vanished” combinations. Recovery requires available consistent history and compatible backup. Recreating a missing component as an empty object does not make that component safe to delete. [Persistence](#storage), [lifecycle evidence](experiments/lifecycle/README.md)

<a id="client"></a>

## 5. Client, reads and role changes

**Ending a wait does not migrate a SQL session.** A processed higher term fails pending handlers with not-leader; tracker epoch resets custom waits and Node stops PG. Hook F/C errors cause PANIC; native SyncRep has its own cancel/terminate paths. Ending PG leaves no live SQL request to “continue” after restart. Ledger entry and command outcome are different objects. [Handlers][role], [tracker][waits], [module][module], [native wait][pg-cancel]

**Independent whole-daemon fencing is not established.** Callback can stop PG while daemon code runs; spawn creates a separate PG group without parent-death termination. Server error can abort the daemon. A callback therefore proves no PG stop for every daemon death/pause. A newer term differs from missing quorum: periodic leader continues its role, with no per-read quorum round there. [PG kill][node-events], [spawn][spawn], [error][abort], [periodic][periodic]

**This relay does not confirm SQL-read freshness.** Proxy selects the unique observed leader+serving through periodic HA status and relays protocol bytes. SQL SELECT does not pass a Raft ReadIndex/lease-validation step before responding; an existing session retains its backend until closed. Observing one serving node while other HA channels are locally unavailable does not prove a current quorum. Hence this path does not support a promise of linearizable reads across arbitrary leadership changes. This is an established absent protocol, not merely a missing new test. [Selection][proxy-select], [relay][proxy-relay], [status bits][status-bits], [periodic][periodic]

**Standby receives only agreed WAL but can lag in redo.** That is not a linearizable-read barrier. No dedicated ReadIndex→MVCC/lock-wait algorithm from Q17–Q19 was found in Dirac; native hot-standby conflict resolution remains PG's responsibility. Attribute neither that algorithm nor a specific deadlock of the absent mechanism to this project. [Delivery][node-apply], [native conflicts][pg-conflict]

**Exactly-once after a lost reply is not provided.** Proxy keeps no SQL request-ID/result state and exposes no operation-outcome API. Commit may have completed before disconnection; retry can perform the work again. This closes the question of an absent deduplication mechanism, not the command outcome of a particular connection failure. Other drivers/exceptions remain outside saved checks. [Relay/close][proxy-relay], [UX limits](user-experience.md#coverage-and-open-questions)

<a id="operations"></a>

## 6. Membership, versions, observability and cost

- **Membership:** ID is the `servers` index; quorum and peer arrays are fixed at creation. RPC/command types have no old/joint/new configuration protocol. `needs_backup` inhibits self-election while retaining voting/replication; not learner admission. Stop, return, a new disk under the previous ID and voter addition differ. No separate protocol establishes safe coexistence of two instances using one ID; identity needs external control. [Config/types][membership], [quorum][quorum], [election guard][election-guard], [full analysis](architecture-analysis.md#membership)
- **Upgrade:** `pg_major_version` selects `install_dir/<major>/bin` and reported sender version. Despite the comment, Node/process paths run no `pg_upgrade`/PGDATA migration. Versioned ledger/old RaftState reader test are not a mixed-version/rolling/rollback contract. LMDB → ledger explicitly requires fresh clusters; hook patch is tied to PG18.7. [Paths][init], [version setting][config-version], [format transition][ledger-transition], [state compatibility test][state-test], [build script][hook-build]
- **Observability:** `/health` is a proxy response; `/primary` is the selected route. `/status` contains applied index and separate PG LSNs, not head/commit/per-voter match or a quorum certificate. This is an established interface limit. [HTTP][http], [status][proxy-status], [details](admin-experience.md#4-what-the-operator-can-observe)
- **Admission / cost:** `write_op_bytes` is a batch threshold, not a total uncommitted-suffix limit. Flush waiting, PG locks/buffers and transport create backpressure, but config/tracker/exec expose no dedicated uncommitted-ledger-gap budget. Code determines format/copy count; admission bound, RTO, rebuild-versus-rewind cost and throughput need workload/storage data. These are absent measurements/separate policy, not an unknown hidden implementation. [Config][config], [publish][publish], [exec][exec] Working-WAL rebuild is not the full physical database rebuild discussed in Q13.
- **Deployment/compatibility:** dependencies, HBA, TLS propagation, shared backup store and upgrade gaps are covered in [admin-experience](admin-experience.md); source does not establish supported packages/images outside the checkout. Conclusions apply to the pinned revision, not every product version.

<a id="compatibility"></a>

### Review addition: WAL geometry and external tablespaces

**WAL geometry constrains integration.** `kWalSegmentSize=16 MiB`, `kWalBlockSize=8192`; filename/LSN calculations, mmap and hook reception use these constants. Node creates the sender with its 16 MiB default. A segment-size parameter on the individual WalSender does not establish arbitrary geometry support throughout the stack. Managed `pg_raft_initdb` calls `pg.init()` without custom WAL-size arguments, matching standard PG18.7 geometry. Other segment/block sizes must not be presented as supported without separate adaptation/verification. [Constants][geometry], [mmap][geometry-mmap], [hook][geometry-hook], [sender default][geometry-sender], [Node][geometry-node], [bootstrap][bootstrap-default].

**Copying PGDATA does not cover arbitrary external tablespaces.** `PgInstance::backup` runs `pg_basebackup -D … -X stream` without `-T` or tar format; PG's default plain format retains absolute tablespace paths without mapping and requires empty destination directories. Here source and backup client share a host: an existing external tablespace cannot be assumed automatically relocated into scratch. Store copy uses `copy_symlinks` and skips symlinks during fsync traversal; restore uses `rsync -a`, preserving links. These paths provide no separate procedure to package, relocate and restore external trees. Thus ordinary-layout support does not establish external-tablespace support; the exact backup failure or rejoin behavior in this layout was not exercised. [Backup command][tablespace-backup], [plain default][pg-basebackup-format], [target paths][pg-tablespace-target], [mapping][pg-tablespace-map], [empty-directory check][pg-tablespace-empty], [store copy][tablespace-copy], [restore][pg-restore].

<a id="mapping"></a>

## 7. Mapping to PGiraffe Q1–Q20

| PGiraffe question | Dirac answer and limit |
| --- | --- |
| Q1. WAL headers | Native PG headers; external Raft metadata |
| Q2. Log position | Sequential ledger index, not record-end LSN |
| Q3. Term / timeline | Separate coordinates; timeline history carried by TimelineOp |
| Q4. Storage | Ledger + term/meta + materialized WAL + PGDATA; not one atomic write |
| Q5. Entry boundary | Arbitrary byte range/operation, not necessarily a complete WAL record |
| Q6. Term start | Separate current-term no-op before full leadership/promotion |
| Q7. RM_RAFT_ID | This design needs no such rmgr: protocol outside PG WAL |
| Q8. Term map | Ledger term/index; no native term→WAL map |
| Q9. Checkpoint state | Ledger/meta and physical backup; no online joint config |
| Q10. Prefix matching | Predecessor term/index and ledger-record chain; stable-state assumption remains |
| Q11. Former-primary repair | WAL rebuild + conditional restore; no universal PGDATA undo |
| Q12. Admission bound | No dedicated gap budget found; no established numeric bound |
| Q13. Rewind vs rebuild cost | Rejoin has no `pg_rewind`; cost unmeasured |
| Q14. Prevent persistent effects | Conditional FlushBuffer/truncate protection; bulk/new storage not covered by a blanket prohibition |
| Q15. Bootstrap | Shared-store physical backup + ledger/WAL catch-up; validation/crash boundaries above |
| Q16. MVCC / quorum | Native visibility and wait reuse; not a universal representation of Raft commit through MVCC |
| Q17. ReadIndex + MVCC | No dedicated algorithm; ordinary standby may lag |
| Q18. Publication gaps | No separate certificate of published SQL prefix; native PG visibility remains |
| Q19. Read waits for its own lock | No dedicated distributed ReadIndex wait; native PG conflict resolution is not redefined |
| Q20. Certify inherited suffix | External ledger no-op commits prefix before promotion; differs from a native-WAL-only marker |

<a id="limits"></a>

## 8. Closed questions and remaining limits

**Strengthened from source:** backend/ledger/WAL fates separated; full leadership and both Figure 8 branches explained conditionally; real 2PC callers listed; CLOG/checkpoint guards traced; concrete bulk path outside a general FlushBuffer proof identified; ledger install distinguished from PGDATA; restore-validation, read, membership and upgrade limits established.

**Not converted into guarantees:** universal logical PGDATA repair, all PG/extension write paths and capture coverage, physical durability of every directory/install boundary, external archive/store consistency, the full client-protocol matrix and actual operational costs. A missing sync/validation operation is not an already observed loss/corruption. One static review is insufficient for a complete formal proof of the concurrent protocol and filesystem.

**Earlier checks retain their scope:** 56 component cases, four three-node smoke modes, targeted tracker/FUSE/PG-hook checks, lifecycle and UX. `no_sync=true`, default sync flags, a controlled endpoint replacing Raft and actual PG+Raft are different conditions. This review adds no Figure 8, 2PC, bulk, power-loss or recovery runs. Numeric operational questions cannot be closed by a function name or a successful unrelated test.

[exec]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L228-L279
[append]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L964-L1041
[ack]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L897-L952
[commit]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274
[node-apply]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485
[records]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L834-L915
[sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1143-L1197
[rotate]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L769-L831
[config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L93
[checked]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963
[ledger-open]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L514-L559
[load-tail]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L668-L704
[start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L84
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[meta]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.h#L420-L436
[compact]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[gc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1436-L1506
[wal-file]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L358-L383
[history]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L153-L179
[rematerialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L24-L50
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[module]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L148-L215
[patch-sync]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L218-L243
[waits]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L5-L68
[role]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L508-L538
[patch-flush]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L95-L140
[pg-defaults]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L126
[noop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L638
[full]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L987-L1022
[node-events]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L487-L514
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[vote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L708-L754
[unclean]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L289-L298
[rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849
[rebuild]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L98-L192
[demote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L762
[ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338
[install-files]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1766-L1837
[install]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L828-L869
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[marker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L43-L55
[rebuild-prefix]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_rebuild.cc#L75-L93
[verify-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L401-L431
[store-get]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L204-L249
[restored]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L293-L309
[spawn]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L94
[abort]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1568
[periodic]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L108-L173
[proxy-select]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[proxy-relay]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[status-bits]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_client_connection.cc#L5-L11
[membership]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_types.h#L174-L202
[quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L41
[election-guard]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L562-L591
[init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L12-L14
[config-version]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L14-L19
[ledger-transition]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md#L29-L44
[state-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger_test.cc#L457-L487
[hook-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[http]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L162-L217
[proxy-status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L389-L446
[publish]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L144
[pg-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[pg-procarray]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2398-L2405
[pg-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L280-L325
[pg-requested]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/replication/syncrep.h#L14-L22
[pg-buffer]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4341-L4397
[pg-clog]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L139-L150
[pg-status]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/transam.c#L239-L256
[pg-slru]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L888-L927
[pg-checkpoint]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7180-L7213
[pg-commit-flag]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1422-L1452
[pg-truncate]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L391-L427
[pg-create]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L108-L178
[pg-delete]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2440-L2478
[pg-bulk]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L242-L307
[pg-bulk-finish]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L130-L218
[pg-fpi]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xloginsert.c#L1180-L1229
[pg-btree]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtsort.c#L1141-L1153
[pg-copy]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L478-L504
[pg-prepare]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1195-L1256
[pg-commit-prepared]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2388-L2411
[pg-abort-prepared]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2465-L2499
[pg-unlogged]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L139-L179
[pg-conflict]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/standby.c#L602-L671
[geometry]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/base.h#L42-L70
[geometry-mmap]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/wal_segment.cc#L49-L74
[geometry-hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L57-L76
[geometry-sender]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.h#L18-L27
[bootstrap-default]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L68-L84
[tablespace-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L342-L368
[tablespace-copy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L33-L58
[pg-basebackup-format]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L2607-L2613
[pg-tablespace-target]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L1142-L1168
[pg-tablespace-map]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L1674-L1695
[pg-tablespace-empty]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_basebackup/pg_basebackup.c#L2062-L2088
[pg-ts-caller]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1462-L1478
[pg-ts-active]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L141-L158
[pg-ts-dirty]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L222-L240
[pg-ts-init]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L555-L561
[geometry-node]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L326-L352
