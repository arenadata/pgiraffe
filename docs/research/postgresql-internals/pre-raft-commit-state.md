# PostgreSQL state before Raft commit: visibility, memory and disk

[Русская версия](pre-raft-commit-state.ru.md) · [Design question 1](../../architecture/design-questions.ru.md#1-figure-8-видимость-запись-страниц-и-изменения-в-памяти-до-raft-commit)

**Architecture follow-up:** [Raft with native PostgreSQL leader execution](native-execution-raft-design.md) specifies proposed publication, service, startup and repair contracts while allowing ordinary memory/page changes before quorum. It is a design proposal with explicit proof obligations.

**Status:** static source study, 2026-12-23. A separate follow-up to the [original page-write study](speculative-pages.md), added by Vladimir Trunov. It assesses visibility, memory, persistence and rejected-history repair. It does not select a new architecture or replace accepted decisions; the original document is preserved separately.

**Source baseline:** upstream PostgreSQL **18.7**, tag `REL_18_7`, commit `f5c41f6681c910b3f69951bf6fb97c6d74605d25` ([S01](#s01)). All PostgreSQL source evidence below uses that commit. Related older studies use 18.0; their line numbers are not used to establish this study's call chains. No servers, builds or experiments were run.

## 1. Findings

| Question | Technical answer |
| --- | --- |
| Is ordinary MVCC invisibility enough? | **No, not as the sole mechanism for replacing a conflicting physical history.** It can hide ordinary tuple versions while the XID remains active, but does not restore overwritten pages, B-tree structure or transaction-status files. Publication, authority and repair/reconstruction are separate obligations. |
| Must changes be prohibited in memory before Raft commit? | **No universal prohibition follows.** Ordinary PG changes heap/B-tree buffers before emitting their WAL. Speculative execution is a candidate if its effects are isolated and a rejected installation is repaired or replaced before reuse. This is a conditional architecture argument, not an implemented Raft guarantee. |
| Must changed pages be prohibited from reaching disk? | **Not if divergent state is explicitly repaired or replaced.** Stock PG permits such writes. Preventing them is an alternative whose completeness and progress are unproved. A guard for heap/B-tree writes alone cannot establish that the persistent database state excludes rejected effects. |
| Is preventing page writes sufficient for restart plus WAL trimming? | **Not by itself.** Commit status, other files, checkpoint/recovery metadata and the replayable WAL must also be consistent with the selected history. Ordinary crash recovery does not consult Raft commitment. |

Evidence for the answers is the execution, visibility, storage and recovery paths in [S02–S20](#sources), not the absence of an error in a test.

### Conceptual model

PostgreSQL normally performs an operation in its working state, records the physical recovery description and later decides the SQL transaction outcome. A physical WAL Raft design therefore has a **speculative working installation** in addition to the agreed log. It must not mistake that installation for the canonical applied state while it contains effects beyond agreement. If every shared-buffer modification is declared canonical application, the ordering contradicts Raft Figure 2. A speculative implementation needs an explicit mapping to the agreed state and proof that rejected effects cannot survive that mapping.

A live heap version can be invisible without disappearing from a buffer or file. Aborting an ordinary transaction on a **retained physical history** leaves dead versions and index structure that PostgreSQL knows how to interpret. Replacing the **physical history itself** is different: old page contents, tuple locations, page LSNs and transaction IDs may no longer correspond to the incoming WAL. Ordinary SQL abort is not a general physical inverse for that operation. [S02–S05, S08, S16](#sources)

Use these distinct boundaries:

| Term | Meaning in this study |
| --- | --- |
| Head | Latest complete candidate entry; insertion reservations and partial bytes are not complete entries. |
| Raft commit | Irrevocable prefix on a particular history under the active voter configuration and term rules. Local WAL flush alone is insufficient. |
| SQL commit record | A WAL record describing the transaction decision. It can exist before Raft commits it. |
| Local committed status | The XID's status in `pg_xact`; not sufficient by itself to determine visibility to a particular snapshot. |
| Publication | Ordinary committed tuple versions become eligible for other sessions' snapshots; existing snapshots retain their isolation semantics. |
| Physical execution/replay | Changes to local pages and auxiliary state. Speculative progress is not canonical Raft `lastApplied`. |
| Client result | Statement results and read-your-writes can precede SQL commit. A successful durable commit promise requires a separate rule; a lost reply does not prove abort. |

Let `C` denote the verified committed **complete WAL record end** on one selected history. It is not a count of SQL transactions. A Raft-committed prefix can contain data records of an SQL transaction that remains open or ultimately aborts. Such pages are not “uncommitted by Raft” merely because their SQL transaction is uncommitted. [Raft Figure 2 and §5.4](https://raft.github.io/raft.pdf#page=4), [WAL mapping](../../architecture/raft-state-mapping.md), [S05–S08](#sources)

## 2. When a dirty page can leave memory

### Execution precedes agreement

The ordinary logged insert path is `ExecInsert → table_tuple_insert → heapam_tuple_insert → heap_insert`. The executor inserts the heap tuple before maintaining indexes. Under the buffer content lock and a critical section, `heap_insert` changes the tuple/visibility-map state, marks dirty, inserts its WAL record, installs the returned LSN and unlocks. `MarkBufferDirty` alone performs no file I/O. [S02](#s02)

`heap_delete` changes tuple transaction fields before WAL insertion. `heap_update` installs the new version, updates the old version's `xmax`/link, marks affected pages dirty, emits WAL and stamps the pages. A non-splitting B-tree insertion similarly executes `PageAddItem → MarkBufferDirty → XLogInsert → PageSetLSN`; splits alter several pages and can require separate parent/root actions. A SQL transaction is not one physical action. [S03](#s03), [S04](#s04)

The connected executor/AM paths are:

| Operation | Call chain |
| --- | --- |
| DELETE | `ExecDelete → ExecDeleteAct → table_tuple_delete → heapam_tuple_delete → heap_delete` |
| UPDATE of a heap tuple | `ExecUpdate → ExecUpdateAct → table_tuple_update → heapam_tuple_update → heap_update` |
| Index insertion when required | `ExecInsertIndexTuples → index_insert → aminsert (btinsert) → _bt_doinsert → _bt_insertonpg`; the latter can split |

Table/Index AM wrappers dispatch through method tables. `ExecUpdateEpilogue` inserts new index entries only when the heap update reports that they are needed; HOT does not imply a new ordinary B-tree entry for every updated tuple. The ordinary paths above exclude FDW-specific execution and cross-partition movement, which have additional branches. [S28](#s28)

```text
Content lock + critical section:
    change buffer bytes → mark dirty → emit WAL H → set page LSN → unlock
                                                                  │
                       eviction / bgwriter / checkpoint can write │
                       after LOCAL WAL flush through H            ↓
SQL transaction:                              more work → SQL COMMIT K
Raft:                           matching durable copies → commit C
```

This is an ordering illustration, not a measured schedule. Data-record agreement may advance during an open transaction. Transaction decision K needs its own coverage.

**Consequence:** obtaining ordinary PG physical WAL while forbidding all corresponding shared-buffer changes first is not achieved by inserting a wait at SQL COMMIT. It requires a different execution/generation arrangement. Waiting for the generated record while holding content locks or a critical section needs a separate progress/failure proof. The code's critical sections are not arbitrary safe locations for a network wait. [S02–S04](#sources)

### Write paths converge, but do not cover every file

| Trigger | Verified path in 18.7 |
| --- | --- |
| Backend eviction | `BufferAlloc → GetVictimBuffer → FlushBuffer`. A dirty victim is written under a shared content lock before reuse. |
| Background writer | `BgBufferSync → SyncOneBuffer → FlushBuffer`; the cleaner can skip pinned/recently used buffers. |
| Checkpoint | `CheckPointBuffers → BufferSync → SyncOneBuffer → FlushBuffer`; checkpoint selection does not wait for each modifying transaction to commit. |

The conditional content-lock acquisition in the eviction path explicitly avoids a buffer-lock deadlock. Disabling bgwriter removes only one of these paths. [S09](#s09), [S10](#s10)

### A page shared by transactions on both sides of C

Suppose a single page contains an agreed insertion at H1 and a later speculative update at H2, with `H1 ≤ C < H2`. The current buffer has both effects and an LSN reflecting the latest WAL-logged modification. It has no ready-made “version at C”. Writing it writes both effects; skipping it also postpones persistence of H1, which remains recoverable only if the required WAL/base are retained. The ordering is by record position, not transaction start time. [S02–S04, S09](#sources)

A candidate `pageLSN ≤ C` check is therefore a **whole-page eligibility rule**, not a way to selectively write committed tuples. It must check the actual stable image about to be written, the matching history and all other output paths. Hint changes and auxiliary files require their own treatment. No completeness claim for this check is established here.

## 3. From local WAL to durable data

### Physical persistence

`FlushBuffer` reads the page LSN. For `BM_PERMANENT`, it invokes `XLogFlush(pageLSN)` and then `smgrwrite(..., skipFsync=false)`. There is no SQL transaction-status test or remote quorum check in this path. [S09](#s09)

The write reaches `smgrwritev → mdwritev → FileWriteV`. A successful file write can remain in the OS cache, but **omitting a later explicit fsync cannot promise that the bytes will not reach storage**. PG registers dirty segments; checkpoint `ProcessSyncRequests → mdsyncfiletag → FileSync` performs synchronization, and a full sync-request queue can make the writer sync immediately. “Prohibit persistence” must distinguish preventing the initial write from merely postponing fsync. [S11](#s11)

`CreateCheckPoint → CheckPointGuts` flushes CLOG, commit timestamps, SUBTRANS, MultiXact, shared buffers and other state, then processes sync requests and checkpoints two-phase state. It updates `pg_control` and evaluates WAL removal. These actions are not governed by Raft `C`. Shutdown can request a shutdown checkpoint; a clean stop is not a discard of dirty state. [S12](#s12), [S13](#s13)

### SQL commit, snapshots and locks

For an ordinary logged transaction with `synchronous_commit=on`, the verified order is:

1. `CommitTransaction → RecordTransactionCommit → XactLogCommitRecord`.
2. `XLogFlush(XactLastRecEnd)`; `TransactionIdCommitTree` marks the XID tree committed.
3. Clear the checkpoint-delay flag and leave the commit critical section.
4. `SyncRepWaitForLSN`, if requested. At this point the writer remains in ProcArray and holds locks.
5. Return to `CommitTransaction`; `ProcArrayEndTransaction` clears advertised XID/subxids under ProcArray synchronization.
6. Run post-commit callbacks, cache invalidation and resource cleanup; release locks. [S06](#s06)

`GetSnapshotData` captures running XIDs. `HeapTupleSatisfiesMVCC` checks snapshot membership and the XID outcome; even a committed tuple hint does not override an excluding snapshot. The writer has separate command-ID rules for its own changes. Thus local committed status during step 4 does not alone publish the new heap tuple to other ordinary MVCC readers. Nor does a new maximum published LSN prove that every earlier decision has finished publication. [S05](#s05), [publication gaps](../../architecture/publication-and-promotion.md#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps)

**Limit:** this concerns ordinary tuple visibility, not absence of all influence. B-tree uniqueness checks use a dirty snapshot and can wait on another XID; transactions can expose lock contention or their own statement results before commit. Sequences and other effects have different contracts. [S21](#s21), [§7](#7-scope-and-exceptions)

`SyncRepWaitForLSN` can return because replication was not requested/configured, a user cancels the wait, a connection is terminated, or configuration releases waiters. The cancellation path warns that local commit already happened. A Raft publication barrier must not inherit these bypasses. Once the XID is locally committed, ordinary `RecordTransactionAbort` rejects an attempt to abort it. Do not solve loss of quorum by reporting a rollback that did not occur. [S07](#s07), [S08](#s08)

### Static counterexample: agreed data, rejected decision, durable pg_xact

This reasoning example assumes a hypothetical integration that gates publication and heap/B-tree page output, but does **not** reconcile `pg_xact` when replacing the WAL suffix. It was not executed. Use an existing CLOG page already initialized before the old common checkpoint, with no retained zero/truncate record resetting X's status during replay. Such a page need not be newly allocated by X; replay of a CLOG zero-page record would change the example. [S27](#s27)

1. An ordinary transaction X inserts data and index entries. Raft commits their complete physical records through H, but X has not committed in SQL. Those pages may legitimately be written with LSNs no greater than C = H.
2. X produces a later SQL commit record K > C. Local WAL through K is flushed, X is marked committed in `pg_xact`, and its backend waits before leaving ProcArray. Raft has not committed K.
3. A checkpoint writes/syncs the changed CLOG page. Its control-file update need not have completed when PG crashes; the old checkpoint can still precede H. No heap/B-tree image beyond C needs to have been written for this case. [S06, S12–S13](#sources)
4. A selected history retains H and rejects K. The hypothetical return procedure trims the suffix but reuses the saved `pg_xact`, then replays selected WAL from the compatible older checkpoint.
5. Replaying a record carrying X advances `nextXid` past X. `StartupCLOG` initializes page tracking; `TrimCLOG` clears unused status positions from `nextXid` onward, **not all committed XIDs lacking a retained commit record**. Startup sets `latestCompletedXid` to `nextXid - 1`. The saved committed bit for X can survive; with no old active backend, an eligible new MVCC snapshot can treat the inserted tuple as committed. [S05](#s05), [S27](#s27)

Thus even **data pages compatible with C** do not make a separately persisted, rejected transaction decision safe to reuse. A complete auxiliary-state barrier or repair/reconstruction excludes this premise. Native recovery is a redo mechanism for its input history, not a general operation to undo arbitrary prior changes to that history.

**Abort and savepoints:** an ordinary abort records the outcome and cleans up resources; it does not restore every heap/index page to its before-image. Subcommit attaches child state to the parent; subabort marks child outcomes. The accepted physical history can retain those records and structural changes. Prepared transactions are separate: lack of a final commit does not imply they may be forgotten. [S08](#s08), [S19](#s19)

## 4. What survives a partition

These are source-derived scenarios, not executed failures. Assume a selected history and a real conflicting suffix; an unavailable acknowledgement alone does not establish that the entry was rejected.

| State beyond C | Leadership lost, processes still alive | PostgreSQL crash and restart | Stopped former primary returning to the group |
| --- | --- | --- | --- |
| Effects truly only in memory; no relevant persistent change | Fence service. Aborting unfinished transactions does not restore the entire working installation to an earlier physical prefix. | Memory disappears, **if** nothing relevant was written, including through the OS cache or another backend. Validate the surviving base and recovery path. | Discarding memory helps only with that precondition. A normal shutdown can write the dirty state. |
| Data WAL durable, no SQL commit record | Local memory still has the physical effects. The retained-history and rejected-history cases differ. | Recovery can recreate the data changes. An ordinary unfinished XID remains invisible if its outcome is not committed; that is not undo of a rejected branch. | Establish compatible files and permitted WAL before replay; if the branch is rejected, do not replay its suffix. |
| Some data pages written | Visibility control does not remove those bytes or LSNs. | A replay ceiling cannot undo pages already present. FPI restoration helps only where the selected WAL actually supplies it. | Repair/replace divergent files or prove their compatibility; trimming alone is insufficient. |
| Checkpoint has advanced | Persistent status/metadata and retained WAL may also have advanced. | Current redo start may not reconstruct the desired earlier state; consistency requirements can prevent an earlier recovery stop. | Preserve the old checkpoint and WAL needed to locate and repair the divergence; if evidence is missing, choose a trusted reconstruction. |
| Local SQL commit record exists, Raft commit not established | XID can already be locally committed. Keeping it active can hide ordinary rows only while the live execution context remains protected. | Redo can restore committed status without knowing the record lacks Raft proof. No former backend remains to hold ProcArray membership. | Do not reopen SQL based on native local commit. Match the selected history and repair/reconstruct first if it conflicts. |

The conditions overlap: a durable SQL commit can coexist with persisted pages and a later checkpoint. Each row highlights an additional reason that one barrier is insufficient. [S05–S16](#sources)

### Figure 8 and the SQL commit record

In (c), the old-term entry at index 2 can be stored on a majority without being committed by that term's copy count. In (d), a later leader can select a conflicting entry. In (e), committing the current-term entry preserves the preceding prefix. The numbers inside the cells are **entry terms**, not transaction IDs or SQL values. [Raft §5.4.2, Figure 8](https://raft.github.io/raft.pdf#page=8)

The PG consequence depends on the mapping. If a SQL commit record lies in the rejected physical suffix, a returned old leader cannot treat it as authoritative merely because it was locally durable. If the selected prefix contains data changes but no final outcome of an ordinary SQL transaction, those records can remain and MVCC can exclude the unfinished versions. A transaction can span both sides of a candidate cut; an index cell is not automatically a whole transaction.

The protection has two parts: correct Raft election/commit preserves the agreed log, while installation reconciliation makes local files represent the selected history. Page-write prevention does not replace election safety; repair does not restore a client guarantee already broken by premature success.

## 5. What PostgreSQL promotion does

### Restart needs both a compatible base and a permitted replay path

Startup derives the redo point from checkpoint/backup metadata. `PerformWalRecovery → ReadRecord → ApplyWalRecord → resource-manager redo` replays available valid WAL; `xact_redo_commit` restores transaction status. Local `pg_wal`, archive and streaming are possible sources. None of these native paths obtains a Raft decision. [S14](#s14), [S15](#s15)

In ordinary crash recovery, `recoveryStopsBefore` ignores recovery-target settings. A configured PITR LSN is consequently not a mandatory Raft ceiling for all starts. Archive recovery targets also cannot turn an already modified base into an earlier image: stopping before consistency is rejected. A ceiling for the new design must cover local/archive/received WAL, complete record boundaries, selected history, startup metadata and the final recovery/promotion transition. [S14](#s14), [S20](#s20)

**Redo is not a universal page replacement.** For a non-restoring block record, `XLogReadBufferForRedoExtended` can return `BLK_DONE` when the existing page LSN is high enough. The FPI branch can restore a supplied image, but the selected suffix need not contain an image for every contaminated page. An LSN comparison does not authenticate a page's history. [S16](#s16)

### Promotion is not reconciliation

A promotion request makes a standby finish recovery; it does not roll back an already replayed suffix. Native code can still consume local WAL while processing the trigger. Completing archive recovery selects a new timeline and writes recovery-end state; ordinary crash recovery does not perform the same branch change. The new timeline is neither a Raft term nor proof that PGDATA was repaired. [S20](#s20)

Keep election, selected-tip certification, local recovery, branch creation and SQL readiness distinct. The inherited-old-term/no-op dependency is still open in [Q20](../../architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal). This study does not resolve it by declaring a promoted server safe.

## 6. Implications for rejoin

### Why neither a memory ban nor a disk-write ban is universally necessary

**Conditional construction:** if clients cannot observe prohibited speculative effects, Raft preserves the committed log, and the old installation is kept out of service until a compatible image plus selected WAL reconstructs it, rejected local pages need not have been prevented. Memory and disk can be used speculatively at the price of repair/replacement. This demonstrates an architecture option under stated assumptions; it is not a complete proof of PGiraffe.

Conversely, safe **reuse without physical repair** needs a stronger invariant: every persistent object needed for startup must be compatible with the selected prefix, and recovery must be unable to reintroduce the rejected suffix. “Heap/B-tree pages were not fsynced” does not establish that invariant. This does not imply that prohibiting every speculative CPU store is required.

### What reconstruction must establish

A sufficient architecture argument for disposable speculative copies has these explicit premises:

1. Raft selects and preserves one committed prefix C; no selected entry or acknowledged durable outcome is lost.
2. The old installation and every speculative consumer are fenced. Old backends, snapshots and buffers are not silently carried into the replacement installation.
3. Obtain an image compatible with a point S on the selected history and the continuous required WAL. It must not contain unreconciled rejected effects; its PG consistency requirements must allow recovery to the chosen cut.
4. Install/recover that image with the selected complete records through the certified target. Restore ordinary transaction and prepared state, and preserve the recipient's independent durable voter state. Never run the rejected suffix merely because it remains locally available.
5. Revalidate authority, the known committed boundary and local readiness before admission. Recovered knowledge may be a trusted lower bound that the protocol advances; this does not require persisting canonical `commitIndex` on every append.

Under those premises, the bytes previously written by the discarded installation are not the base of the admitted state. Their existence therefore does not require a universal pre-quorum memory/page-write ban. Missing any premise invalidates that argument. This is not a procedure for truncating arbitrary live PGDATA, nor proof that every PG feature satisfies the abstraction.

### Comparative architecture matrix

All rows additionally require correct consensus, durable term/vote state, authority checks and a defined client contract. None is automatically supplied by upstream PG.

| Variant | What is permitted before Raft commit | Under what conditions | How rejected-history effects are removed | PostgreSQL changes | Limitations and cost |
| --- | --- | --- | --- | --- | --- |
| A. Visibility barrier with ordinary writes | Existing memory changes, local WAL and data-file writes | Mandatory publication/authority rules; no claim that files remain clean | MVCC alone does not reconcile a conflicting branch. Add explicit repair/reconstruction, which turns this into C | Ordinary commit/ProcArray, prepared decisions, read/output admission and restart enforcement need coverage | Good match for normal execution; retained dirty state and wait bypasses remain risks until covered |
| B. Visibility barrier plus page-write prevention | Memory changes and durable WAL; guarded page images only | Complete persistence coverage, recoverable compatible base, retained selected WAL, mandatory replay selection and admission bounds | Discard all old runtime state, reconcile auxiliary files, select correct WAL and reconstruct; rewind-free reuse remains unproved | Buffer/storage/SLRU/checkpoint/startup paths, not just SQL commit or walwriter | Whole-page blocking, finite buffers, large statements and checkpoint/shutdown progress; an unimplemented candidate |
| C. Speculative execution plus offline repair | Ordinary memory, WAL and page persistence | Fence rejected installation; preserve evidence; certify compatible source/state and protect local voter metadata | Rewind for a supported fork plus source redo, otherwise restore/rebuild; startup remains isolated | Native storage repair exists; Raft integration and publication/admission are additional work. Reuse local redo with own Raft transport | Rejoin I/O, downtime for the old copy, source load and retained WAL; no automatic session continuation |
| D. Agreement before changing the working PG installation | Only local protocol/input state; target data state changes after agreement | Define the agreed payload and deterministic/application contract before choosing enforcement points | Rejected inputs never affect target data; generated private copies must be disposable | SQL/command state-machine design, or isolated generation/shadow execution followed by selected physical replay; substantial redesign | Ordinary physical WAL usually needs prior execution. SQL text alone is not deterministic PG execution. Shadow generation and public replay add copies, mapping and lifecycle cost |

Variant D forbids changes to **the target database installation**, not all RAM writes: even Raft must buffer and persist inputs and election state. An isolated WAL generator is a separate speculative installation, not proof that ordinary PG generated WAL without execution.

### Rewind and rebuild: conditional mechanisms

The existing [Q11 policy](../../decisions/former-primary-rejoin.md) selects fencing and stopping a divergent former primary, `pg_rewind` when safe and rebuild otherwise. A compatible ancestor can catch up without either. That baseline is preserved, not re-approved as a finished Raft integration.

`pg_rewind` identifies timeline ancestry, finds a preceding common checkpoint, scans **target** WAL for changed blocks, plans file actions, copies selected blocks/other files and prepares source-history recovery. It repairs physical files rather than executing inverse WAL. Preserve the target's old WAL before trimming it. [S17](#s17)

It requires compatible clusters, a stopped target and the relevant WAL; checksums or `wal_log_hints` and `full_page_writes` have to satisfy its prerequisites throughout the relevant history. Equal timeline IDs take a no-rewind path without a bytewise history comparison. Raft terms alone cannot describe the fork to this tool. Unsupported or ambiguous forks require another verified repair method or a trusted rebuild. Its optional single-user cleanup can replay the old local branch before repair; that must remain isolated from clients/voting and must be reconciled with any new mandatory replay barrier. [S17](#s17), [S18](#s18)

Rebuilding from a trusted image and selected WAL is also conditional: prove image consistency, continuous WAL, crash-safe installation and preservation of this voter's durable identity/term/vote. Do not copy the donor's voting identity. A backup containing the same unselected speculative state is not a trusted replacement merely because PG can restore it. See [bootstrap](../../recovery/follower-bootstrap.md).

### Progress under page-write prevention

- **Buffer pressure:** finite shared buffers require dirty victims to be written before reuse. With every candidate blocked above C, a naive wait can stall allocation. Pinning them instead is not a solution: stock clock sweep reports exhaustion when all are pinned. The hypothetical modification's exact failure mode is not established by that stock error. [S09, S10, S22](#sources)
- **Large transactions:** waiting for the whole SQL transaction before allowing any page out can exhaust memory before the commit record is generated. Raft-committing data records during execution changes that argument; SQL atomicity still depends on the later decision. Bound distinct protected pages and outstanding reservations, not just transaction count or WAL bytes.
- **Lost quorum:** choose backpressure/admission or an explicit failure policy; safety need not imply continued writes without a majority. Preserve capacity for consensus/control work and for safe shutdown or reconstruction.
- **Checkpoint/shutdown:** skipping guarded pages cannot publish an ordinary completed checkpoint with unjustified recovery guarantees. Keeping a checkpoint blocked can grow WAL retention. A normal shutdown may wait/write; an immediate stop discards RAM but does not undo earlier file writes. [S12](#s12)
- **Locks and I/O:** page writers hold content locks/I/O state; committing backends hold transaction resources. A network wait inserted there requires proof that the worker and quorum can progress without those resources. Lowering `shared_buffers` or disabling bgwriter is not such a proof.

### Extension boundaries

Transaction callbacks are real interfaces. `XACT_EVENT_PRE_COMMIT` runs **before** the ordinary commit record is emitted; waiting there can cover previous WAL but not the final record that does not yet exist. `XACT_EVENT_COMMIT` runs **after** ProcArray publication. Neither callback alone implements the desired barrier on the ordinary commit record. Prepared-resolution paths require separate analysis. [S06, S19, S23](#sources)

A custom resource manager owns its custom records; its registration cannot replace existing heap/transaction managers, and its redo callback is not a general intercept of all ordinary WAL. `FlushBuffer` and `ApplyWalRecord` are internal static functions; their examined call sites do not provide the required general consensus callbacks. This is a limitation of the traced integration points, **not a proof that every extension-only design is impossible**. A restricted SQL contract, a custom access method or separate execution changes the problem and needs its own analysis. Injection points used by tests are not a production integration guarantee. [S09, S14, S23](#sources)

The study does not propose native PG inter-node streaming as PGiraffe's transport. SyncRep is examined for its local ordering and failure semantics; own Raft delivery can reuse local generation/storage/redo. This matches the [product constraint](../../project-principles.md#4-architectural-constraint-implement-replication-through-raft).

## 7. Scope and exceptions

| State/effect | What this trace establishes | What remains to prove |
| --- | --- | --- |
| Logged heap and B-tree, including splits | Memory-first operations, native MVCC, page write paths, WAL/LSN ordering and redo conditions | A complete implementation of publication, speculative-state reconciliation and authority |
| `pg_xact`, SUBTRANS, MultiXact, commit timestamps, two-phase state | Separate checkpoint/SLRU paths exist; normal commit can be durable before a synchronous wait | Correct coverage of every update, eviction, truncation and repair, including interrupted operations |
| Catalogs, DDL and relation files | Heap MVCC is not the whole operation: storage creation/truncation/deletion, relmap/cache invalidation and direct bulk output require attention | Operation-by-operation audit, including nontransactional utility commands; no general DDL safety claim |
| Sequences | `nextval` modifies shared state; WAL can reserve a future range. Native sequence effects are not ordinary MVCC row publication or rollback | Contract for returned values across leader loss; native gaps may be acceptable, externally promised uniqueness needs explicit handling |
| Pruning, vacuum, freezing, hints, VM/FSM | Physical/background changes are not exhausted by user INSERT/UPDATE/DELETE; hint/VM effects already appear in the traced paths | Full maintenance/retention audit; no assertion that a tuple-commit barrier covers them |
| Unlogged and temporary objects | Outside the ordinary permanent WAL prefix model; unlogged pages do not use the same WAL-flush condition | Supported feature set and client/session behavior; no inherited durable Raft guarantee |
| Logical decoding, backups, notifications, functions with external effects | Other consumers can escape an ordinary heap-reader barrier | Explicit output/admission rules. Discarding pages cannot retract an external action already taken |

Sources: [S02–S04, S08, S12–S13, S19, S21, S24–S26](#sources). This is a focused architectural source study, not a complete audit of every resource manager or PostgreSQL feature.

## 8. Proof obligations and conclusions

**Established from source:** stock PG permits memory and page effects before SQL commit; ordinary local WAL ordering does not enforce consensus; ProcArray/MVCC can separate live row visibility from local commit status; stock wait cancellation and crash recovery do not provide a mandatory Raft barrier; WAL trimming is not a general physical undo.

**Conditional conclusion:** neither a blanket prohibition of speculative memory changes nor a blanket prohibition of speculative page writes is required if a fenced installation is reliably repaired/replaced before reuse and prohibited observations are excluded. This does not prove the complete consensus/storage refinement for PGiraffe.

**Still open, with specific missing evidence:**

1. **Publication:** identify all normal/parallel/prepared/abort and external-output paths; specify an atomic decision/authority check and behavior on cancellation, worker death and post-local-commit failure. Prove no bypass publishes an unselected outcome.
2. **Persistent-state prevention:** enumerate every protected object and writer, their metadata and retention dependencies; prove restart can reconstruct the selected history without using rejected state. A heap/B-tree gate does not close Q14.
3. **Live branch replacement:** specify an actual undo/versioning mechanism covering pages, indexes, XID trees, caches, locks, files and waiters. No such general live mechanism was established in the inspected native abort path.
4. **Restart and promotion:** define the trusted base, selected history and complete-record replay boundary before any unsafe local replay or admission; resolve inherited-tip certification and restart during branch creation. Existing checkpoint and PITR controls do not supply this protocol.
5. **Repair:** establish unique branch identity, retained target/source WAL, crash-safe repair/rebuild, donor eligibility and voter-state preservation. Source code of the stock tool does not prove safety for same-timeline divergence or an arbitrary Raft mapping.
6. **Progress:** bound protected pages/reservations and dependent work; specify checkpoint, shutdown and failure policy; show that transport and persistence needed for consensus do not wait on the barrier they must advance. No performance estimates are claimed.

These are design/proof tasks, not merely a request for “more tests”. Later tests can check an implementation against them. The immediate conclusion is to choose between **preventing persistent divergence** and **accepting divergence with explicit reconciliation**, while separately enforcing observation and consensus rules.

## 9. Consistency with the existing corpus

- [Design question 1](../../architecture/design-questions.ru.md) remains a research question; its three restrictions are not assumed necessary. This study supplies conditional answers and uncovered obligations.
- [Commit replication](commit-replication.md) and [WAL emission](wal-emission.md) describe 18.0. Their core distinctions are supported by the 18.7 paths above; their illustrative native-transport diagrams do not override the own-Raft-transport product constraint.
- [Q11](../../decisions/former-primary-rejoin.md) is an accepted rejoin baseline. Q14's rewind-free prevention alternative remains open. Researching it does not silently replace Q11.
- [Q16 speculative replay](../../architecture/speculative-replay.md) is an alternative to committed-only follower replay. If followers apply a rejected suffix, the reconciliation obligation extends to them as well; this study does not promote that candidate to an accepted design.
- [Extension feasibility](../../architecture/extension-feasibility.md) remains an implementation proposal. Presence of callbacks or internal redo code is not proof of complete enforcement.

**Wording corrected:** “before SQL commit”, “before Raft commit” and “before client reply” have different meanings. “A changed page is written” is distinct from “explicitly fsynced”; delaying fsync alone does not prevent persistence. “No data pages persisted” is distinct from “all state needed for reuse excludes rejected history”. Earlier section anchors are retained for comparison with the [original study](speculative-pages.md); this separate document covers all three levels.


<a id="sources"></a>

## 10. Sources and reproducibility

The source links above are immutable. Reproduce the static trace by checking out `REL_18_7`, verifying the stated SHA and following the named functions in that tree. Configuration scope: ordinary permanent logged heap/B-tree, `fsync=on`, reliable storage and `synchronous_commit=on` for the normal commit chain; other modes are discussed explicitly, not assumed equivalent. Raft membership/log mapping and PGiraffe enforcement remain design inputs.

<a id="s01"></a>

**S01. Version:** [configure.ac:20](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/configure.ac#L20), [meson.build:11](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/meson.build#L11).

<a id="s02"></a>

**S02. INSERT: executor, heap handler, critical section, WAL:** [nodeModifyTable.c:1233](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/nodeModifyTable.c#L1233), [heapam_handler.c:244](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_handler.c#L244), [heapam.c:2139](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2139), [heapam.c:2250](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2250), [README:439](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/README#L439).

<a id="s03"></a>

**S03. DELETE:** [heapam.c:3126](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L3126), [heapam.c:3208](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L3208), [heapam.c:4270](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L4270), [heapam.c:4324](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L4324).

<a id="s04"></a>

**S04. B-tree insertion and split:** [nbtinsert.c:1274](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L1274), [nbtinsert.c:1389](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L1389), [nbtinsert.c:1944](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L1944), [README:471](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/README#L471).

<a id="s05"></a>

**S05. Snapshots, visibility, ProcArray:** [heapam_visibility.c:960](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L960), [heapam_visibility.c:1063](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L1063), [procarray.c:2175](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2175), [procarray.c:2324](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2324), [procarray.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L667).

<a id="s06"></a>

**S06. Ordinary commit:** [xact.c:1446](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1446), [xact.c:1506](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1506), [xact.c:1518](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1518), [xact.c:1546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1546), [xact.c:1567](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567), [xact.c:2405](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2405), [xact.c:2453](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2453).

<a id="s07"></a>

**S07. SyncRep bypasses and cancellation:** [syncrep.c:148](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L148), [syncrep.c:300](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L300), [syncrep.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L317), [syncrep.c:964](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L964).

<a id="s08"></a>

**S08. Abort and subtransactions:** [xact.c:1802](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1802), [xact.c:1861](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1861), [xact.c:2952](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2952), [xact.c:5125](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5125), [xact.c:5348](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5348).

<a id="s09"></a>

**S09. FlushBuffer: WAL before data, file output:** [bufmgr.c:4307](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4307), [bufmgr.c:4371](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4371), [bufmgr.c:4393](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4393), [xlog.c:2777](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2777).

<a id="s10"></a>

**S10. Eviction, bgwriter, checkpoint buffer paths:** [bufmgr.c:2009](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L2009), [bufmgr.c:2354](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L2354), [bufmgr.c:2453](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L2453), [bufmgr.c:3577](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L3577), [bufmgr.c:3865](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L3865), [bufmgr.c:3941](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L3941).

<a id="s11"></a>

**S11. File write and sync:** [smgr.h:131](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/storage/smgr.h#L131), [smgr.c:791](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/smgr.c#L791), [md.c:1110](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/md.c#L1110), [md.c:1516](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/md.c#L1516), [sync.c:414](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/sync/sync.c#L414), [md.c:1926](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/md.c#L1926), [fd.c:2355](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/file/fd.c#L2355).

<a id="s12"></a>

**S12. Checkpoint, control file, retention, shutdown:** [xlog.c:6636](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6636), [xlog.c:7213](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7213), [xlog.c:7289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7289), [xlog.c:7367](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7367), [xlog.c:7546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7546).

<a id="s13"></a>

**S13. CLOG:** [clog.c:937](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L937), [slru.c:732](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L732), [slru.c:893](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L893), [slru.c:924](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L924).

<a id="s14"></a>

**S14. Recovery start, apply and targets:** [xlogrecovery.c:796](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L796), [xlogrecovery.c:1686](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1686), [xlogrecovery.c:1856](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1856), [xlogrecovery.c:1873](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1873), [xlogrecovery.c:1943](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1943), [xlogrecovery.c:2026](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2026), [xlogrecovery.c:2625](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2625).

<a id="s15"></a>

**S15. Transaction outcome redo:** [xact.c:6151](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L6151), [xact.c:6183](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L6183), [xact.c:6305](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L6305).

<a id="s16"></a>

**S16. Page redo: FPI versus LSN skip:** [xlogutils.c:396](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L396), [xlogutils.c:445](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L445).

<a id="s17"></a>

**S17. pg_rewind: ancestry, target WAL, file actions:** [pg_rewind.c:321](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L321), [pg_rewind.c:373](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L373), [pg_rewind.c:392](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L392), [pg_rewind.c:462](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L462), [pg_rewind.c:488](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L488), [pg_rewind.c:555](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L555), [pg_rewind.c:735](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L735), [parsexlog.c:168](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/parsexlog.c#L168).

<a id="s18"></a>

**S18. pg_rewind: documented prerequisites and recovery:** [pg_rewind.sgml:82](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L82), [pg_rewind.sgml:96](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L96), [pg_rewind.sgml:384](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L384).

<a id="s19"></a>

**S19. Prepare and prepared outcomes:** [twophase.c:1144](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1144), [twophase.c:1256](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1256), [twophase.c:1553](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1553), [twophase.c:2398](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2398), [twophase.c:2411](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2411), [twophase.c:2486](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2486), [twophase.c:2499](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2499).

<a id="s20"></a>

**S20. Promotion, remaining replay, timeline fork:** [xlogfuncs.c:670](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogfuncs.c#L670), [xlogrecovery.c:3667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3667), [xlog.c:5970](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5970), [xlog.c:5984](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5984), [xlog.c:6015](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6015), [xlog.c:6145](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6145).

<a id="s21"></a>

**S21. B-tree uniqueness sees in-progress XIDs:** [nbtinsert.c:210](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L210), [nbtinsert.c:227](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L227), [nbtinsert.c:408](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L408), [nbtinsert.c:556](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L556).

<a id="s22"></a>

**S22. Finite buffer pool:** [freelist.c:196](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/freelist.c#L196), [freelist.c:314](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/freelist.c#L314), [freelist.c:353](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/freelist.c#L353).

<a id="s23"></a>

**S23. Extension callbacks and custom WAL managers:** [xact.h:128](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xact.h#L128), [xact.c:2296](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2296), [xact.c:2423](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2423), [rmgr.c:105](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/rmgr.c#L105).

<a id="s24"></a>

**S24. Direct/bulk storage and relation lifecycle:** [bulk_write.c:4](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L4), [bulk_write.c:130](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L130), [bulk_write.c:242](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L242), [xloginsert.c:1180](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xloginsert.c#L1180), [storage.c:122](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L122), [storage.c:289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L289), [storage.c:673](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L673).

<a id="s25"></a>

**S25. Sequences and WAL:** [sequence.c:635](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L635), [sequence.c:816](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L816), [sequence.c:834](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L834), [sequence.c:957](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L957).

<a id="s26"></a>

**S26. Maintenance and other consumers:** [pruneheap.c:350](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/pruneheap.c#L350), [pruneheap.c:785](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/pruneheap.c#L785), [pruneheap.c:2169](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/pruneheap.c#L2169), [decode.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L667), [decode.c:734](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L734), [xlog.c:7546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7546).

<a id="s27"></a>

**S27. CLOG startup/trim and recovered XID bounds:** [clog.c:877](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L877), [clog.c:892](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L892), [clog.c:1107](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L1107), [xlogrecovery.c:1957](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1957), [xlog.c:6115](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6115), [xlog.c:6131](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6131), [procarray.c:2247](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2247).

<a id="s28"></a>

**S28. DML executor and access-method call chains:** [nodeModifyTable.c:1507](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/nodeModifyTable.c#L1507), [nodeModifyTable.c:2178](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/nodeModifyTable.c#L2178), [nodeModifyTable.c:2311](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/nodeModifyTable.c#L2311), [nodeModifyTable.c:2329](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/nodeModifyTable.c#L2329), [tableam.h:1367](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/tableam.h#L1367), [tableam.h:1456](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/tableam.h#L1456), [tableam.h:1500](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/tableam.h#L1500), [heapam_handler.c:303](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_handler.c#L303), [heapam_handler.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_handler.c#L317), [execIndexing.c:451](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/executor/execIndexing.c#L451), [indexam.c:213](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/index/indexam.c#L213), [nbtree.c:208](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtree.c#L208), [nbtinsert.c:260](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L260).

Additional primary documentation: [WAL](https://www.postgresql.org/docs/18/wal-intro.html), [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html), [sequences](https://www.postgresql.org/docs/18/functions-sequence.html), [asynchronous commit](https://www.postgresql.org/docs/18/wal-async-commit.html), [custom WAL managers](https://www.postgresql.org/docs/18/custom-rmgr.html), [Raft Figure 2](https://raft.github.io/raft.pdf#page=4), [Raft Figure 8](https://raft.github.io/raft.pdf#page=8).
