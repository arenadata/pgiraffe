# Raft with native PostgreSQL leader execution

[Русская версия](native-execution-raft-design.ru.md) · [State before Raft commit](pre-raft-commit-state.md) · [Design questions](../../architecture/design-questions.ru.md)

**Status:** architecture proposal and static source study, 2026-12-23. No implementation, build, server or experiment. The fixed premise is native leader SQL execution, shared-buffer changes, eviction, bgwriter and data-page persistence before Raft commit. Existing decisions are not changed.

**Baseline:** PostgreSQL 18.7, `REL_18_7`, `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. Source chains below use this revision. Earlier corpus studies use 18.0 and are context, not substituted source evidence. Names beginning `PgRaft` and lifecycle states below are proposed contracts, not existing PostgreSQL APIs.

**Initial design choice:** agreement before modifying the working PG installation, or speculative memory and page changes with publication control and recovery. This study examines the second option. In an ordinary logged INSERT, the buffer is modified before `XLogInsert`; the first option needs a different execution or WAL-generation arrangement, not just a wait before COMMIT. Patch size and complexity have not been compared here. [N01](#n01), [comparison of architectural alternatives](pre-raft-commit-state.md#6-implications-for-rejoin).

## Architectural answer: five main decisions

**Proposed architecture: speculative PostgreSQL execution with repair of a divergent working copy before returning it to service.** Memory changes and page writes are permitted before quorum agreement under the following conditions.

1. **Raft determines the final history.**

   Locally written pages, WAL and SQL commit do not yet mean that the cluster has accepted the corresponding decision. The PostgreSQL working copy may contain unconfirmed changes.

2. **Separation of execution and publication of the result.**

   PostgreSQL executes SQL and writes pages normally. Publication of the corresponding transaction outcome to other clients and a successful COMMIT acknowledgement are blocked until Raft commit. Changes within an open transaction remain visible to its owner.

3. **Recovery by stopping and repairing the copy.**

   If its history conflicts with the new history, the former leader is removed from service and stopped. Its state is brought into line with the selected history through safely applicable `pg_rewind` or restoration of a verified copy followed by replay. Repair covers pages and transaction statuses, not only WAL.

4. **Separate admission to client service after startup and elections.**

   After restart or election, the node checks its history, brings local state into line and establishes the required consensus guarantees. Client service opens only after these checks.

5. **Preservation of recovery capability.**

   The necessary log and a verified starting state are retained. Replacing a node's data must not roll back its durable Raft promises — term and vote. In normal operation, followers replay only the committed prefix, limiting the spread of speculative state.

The cost is that the former leader may need to be stopped and recovered. Universal physical rollback inside a running PostgreSQL is not required. The correctness of publication, admission and recovery barriers requires proof.

<a id="quorum-lag-overview"></a>

## Quorum lag: execution and visibility

**Native physical execution of ordinary logged PostgreSQL transactions is preserved; their completion protocol gains a Raft publication barrier. Rejoining a divergent former leader requires a separate PGDATA repair mechanism.**

<a id="native-execution-publication-barrier"></a>

### What stays native and where the barrier belongs

**LSNs are assigned normally when WAL is generated.** PG executes changes, writes WAL and may persist pages before quorum agreement. The leader's working copy contains speculative state. [N01, N10](#sources)

The proposal is to **defer transaction publication**:

- its COMMIT record already has an LSN and may be persisted locally;
- the backend is held before its XID is removed from ProcArray.

Until Raft commit covers that COMMIT record, ordinary MVCC visibility of its changes to other transactions is withheld and a successful COMMIT is not acknowledged to the client. This rule concerns ordinary row publication; own changes remain visible to their owner under native rules. [N02–N05](#sources)

**MVCC remains native:** row-version visibility rules and isolation-level semantics are preserved. Raft controls admission to publication of a local decision; additional Raft checks for reads and other observation paths are described in [§4](#4-authority-snapshots-and-other-outputs).

If history diverges after a leader change, the former leader's physical installation is repaired separately using safely applicable `pg_rewind` or a rebuild. **The publication barrier does not undo page changes already written.** [N17](#n17)

The barrier precedes transaction publication. For an ordinary logged transaction with an assigned XID, `synchronous_commit=on` and `fsync=on`, the proposed integration follows this sequence:

```text
COMMIT record → local WAL flush → committed status in pg_xact
→ mandatory wait for Raft commit
→ ProcArrayEndTransaction → cleanup → successful COMMIT response
```

Stock PostgreSQL already has a suitable interval: during the SyncRep wait, the XID is marked committed but remains active in ProcArray, and transaction locks are still held. The wait occurs after leaving the commit critical section; XID removal happens later. [Wait after local commitment](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1557), [subsequent ProcArrayEndTransaction](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2400).

Ordinary row visibility mechanisms are preserved. Mandatory waiting, cancellation, backend exit and restart require additional integration. A suitable location does not prove a minimal patch or coverage of every PG feature. Native SyncRep permits the wait to be bypassed; asynchronous local commit uses a different branch. Independence of the Raft barrier from session settings is described in [§3](#3-ordinary-write-and-publication). [N02–N05, N09](#sources)

### Why several transactions can be waiting

**Quorum agreement can lag several concurrent transactions.** PostgreSQL has executed their changes, may have written pages, and has persisted COMMIT records, while Raft has not yet committed the corresponding decisions. Local committed status is permitted; publication of an unconfirmed outcome and a successful COMMIT response remain blocked.

Example for the proposed design with three independent backends and ordinary logged transactions:

| Transaction | Local COMMIT record persisted | Local status | Decision committed by Raft | Backend |
| --- | --- | --- | --- | --- |
| T1 | Yes | committed | No | Waiting for publication |
| T2 | Yes | committed | No | Waiting for publication |
| T3 | Yes | committed | No | Waiting for publication |

The holding and completion mechanism:

1. **Execution proceeds independently.** One waiting backend does not stop all others. Other transactions can reach their own barriers unless blocked by its resources. A backend waiting for T1 to finish does not sequentially execute T2 and T3.
2. **Each transaction remains active for MVCC until its own decision is certified.** The barrier holds it before removal of its XID from ProcArray, the set of active transactions. This keeps the new versions of several transactions simultaneously invisible to other ordinary MVCC readers, while retaining physical changes in memory and files. For UPDATE/DELETE, previous versions remain visible according to the snapshot.
3. **Raft commits a log prefix.** Commitment progress can permit several transactions to complete at once; no separate network round is required for every WAL record. Release requires coverage of the COMMIT record under term and configuration rules, not merely copies on a majority.
4. **Resources bound the backlog.** Waiting transactions hold locks and occupy backends; WAL grows. New work needs limits. Losing the owner of an unresolved decision closes the installation before unsafe cleanup and leads to qualified recovery.

<a id="raft-integration-scope"></a>

### Change boundaries: commit, recovery and rejoin

**Native physical execution is preserved:**

- LSN assignment;
- WAL generation;
- buffer changes;
- eviction and page writes. [N01, N10](#sources)

**The commit flow gains a mandatory Raft commit wait before XID removal from ProcArray**, after leaving the commit critical section. The transaction is already locally committed, but publication to other ordinary MVCC transactions remains withheld. This distinction already exists in PG: `TransactionIdDidCommit` and `TransactionIdIsInProgress` can both return `true` at the same time. [Visibility implementation comment](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L13), [N02–N05](#sources).

**Recovery and rejoin through `pg_rewind` also require Raft integration.** A crash removes the old protection provided by ProcArray; restart remains closed to service until the selected history and physical state are qualified. Divergence requires repair/rebuild and verified recovery. The entire recovery and rejoin workflow must be Raft-aware.

Integration is required for:

- transaction completion and failure handling for waiting backends;
- startup/recovery and service admission;
- the former-leader rejoin procedure. [N09, N11–N12, N17](#sources)

**A Raft-aware procedure does not necessarily require patching `pg_rewind` itself.** Reuse without changes depends on the mapping of Raft history to WAL and timelines, the tool's prerequisites, and installation/admission control. Whether the tool needs a patch remains open; its native behavior alone does not establish Raft integration correctness. [Recovery details](#6-rejoin-physical-repair-and-retention).

MVCC protects ordinary row visibility; prepared transactions, sequences, transaction metadata and external effects require separate coverage. [Other observation paths](#4-authority-snapshots-and-other-outputs).

Details: [concurrent waiting and MVCC](#parallel-commit-publication), [waiting-process failures](#cancellation-process-exit-and-worker-failure), [other observation paths](#4-authority-snapshots-and-other-outputs).

<a id="rejoin-repair-overview"></a>

### Why the barrier is insufficient after a crash

A transaction may have persisted changed pages, a COMMIT record and local committed status, then stopped at the Raft barrier. After a crash and runtime-state reconstruction, the old backend and its active XID in ProcArray are gone. Native COMMIT redo restores committed status without checking Raft's decision. A former leader must therefore start **with service admission closed** until its selected history and physical installation are qualified. Isolated recovery to prepare a repair is permitted separately. [Commit recovery](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L6174), [lifecycle and recovery modes](#5-lifecycle-restart-and-new-leader-bootstrap).

A missing acknowledgement does not prove rejection: the selected history determines the entry's fate. The committed prefix is preserved; repair addresses effects of a genuinely conflicting uncommitted suffix.

### How to return a divergent installation

**Accepted Q11 baseline: stop the divergent installation, repair or replace it, then return it to service.** [Former-primary rejoin policy](../../decisions/former-primary-rejoin.md).

First close service and stop the instance. Preserve old WAL, branch history and required Raft metadata before overwriting files: target WAL is needed to identify changed blocks. Protect local identity, term and vote from replacement with donor data.

| Former leader's state | Action |
| --- | --- |
| Verified compatible ancestor; physical installation is compatible | Catch up on the selected WAL if the required records are available |
| Divergent branch for which `pg_rewind` applicability is established | Repair files and recover on the selected history |
| Rewind applicability is unproved, WAL is insufficient or repair failed | Rebuild from a qualified image and the required WAL |

`pg_rewind` identifies timeline divergence, reads target WAL from the preceding checkpoint and copies required blocks from the source. Reconstruction also covers other files, including `pg_xact`; this is physical repair rather than SQL rollback. After repair, the own transport supplies the required WAL of the selected history for replay through a qualified recovery boundary. Admission opens only after checking state and node role; successful tool completion is insufficient. If lost term/vote cannot be safely re-established, the voting identity stays closed pending replacement/reconfiguration. [N17](#n17), [detailed rejoin protocol](#6-rejoin-physical-repair-and-retention).

### Why WAL trimming is insufficient

**Trimming WAL does not remove effects already persisted in heap, indexes, `pg_xact` and other files.** During redo without restoring a full-page image, PostgreSQL can return `BLK_DONE` if the page LSN is high enough. A high page LSN does not certify the correct branch. [Page LSN check](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L444).

Recovery applicability needs separate checks:

- Rewind needs valid timeline histories, required WAL, checksums or `wal_log_hints`, and `full_page_writes` under its prerequisites. With equal timeline IDs, stock code chooses the no-rewind path without comparing WAL bytes.
- The source can also contain speculative state. For a live primary source, the tool requires recovery through the source's final insertion position, which may exceed known Raft commitment. Qualify the image and the entire required recovery interval against the selected history, and certify that interval before admitting a normal follower.
- Interrupted recovery remains closed; file replacement must not roll back local Raft promises. [N17–N18](#sources)

**The barrier protects publication during execution; physical recovery removes effects of rejected history before the installation is reused.** The correctness of their combined implementation requires proof.

---

## 1. Answer and guarantee

**A conditional design is possible: keep native speculative execution, control publication, and repair or replace a divergent installation before reuse.** This does not establish a complete implementation or unrestricted PostgreSQL compatibility. Adding a normal synchronous-replication wait alone cannot supply the guarantee.

The main candidate is a preloaded consensus module with own inter-node RPCs, core enforcement at transaction/service/startup boundaries, and a packaged local repair controller. Heap/B-tree modification and ordinary page writing stay native. Integration work moves to the boundaries that determine when the working state is trusted and observable. [N01–N09](#sources)

The Raft requirement is **preserve the committed prefix and replace a conflicting uncommitted suffix**. An uncommitted but compatible suffix may survive and become committed later. “No rejected effects” means no effect on the admitted state, SQL guarantees or certified state transfers; it does not mean erasing every old file or diagnostic trace. [Raft Figure 2 and §5.4](https://raft.github.io/raft.pdf#page=4)

Four independent obligations must hold:

1. Durable matching history, election metadata, term/configuration-aware commitment and valid leadership/read protocols.
2. No publication of an unconfirmed SQL decision through a protected observation path.
3. No admission of a locally recovered/repaired database until its history and physical state are qualified.
4. Crash-safe retirement/reconstruction of rejected state, including auxiliary files and local voting promises.

A client can observe its own uncommitted writes and provisional statement results under the normal SQL transaction contract. A successful durable commit must cover its decision; a failed connection can leave the outcome unknown. No session migration or exactly-once retry mechanism is implied. A committed operation can finish after leadership loss; leadership loss cannot revoke its commitment. [N02–N07, N15](#sources), [Raft §8](https://raft.github.io/raft.pdf#page=13)

**Scope of the proposed first implementation:** ordinary permanent logged heap/B-tree transactions, native MVCC and an authorized leader serving SQL. Followers have no local user SQL and use committed-only replay in the normal follower mode. Prepared outcomes require the explicit integration below. DDL, sequences, unlogged objects, arbitrary extensions and external outputs are not silently included in a universal guarantee; their admission policy is specified in §9.

**Assumptions to enforce:** crash/restart failures and correct Raft participants; reliable durable I/O with `fsync=on`; a qualified initial image; compatible WAL/resource-manager formats; `wal_level` at least `replica` so operations are sufficiently WAL-logged for physical reconstruction. That setting selects WAL content, not native inter-node PG transport. The rewind path additionally requires its checksums/`wal_log_hints` and `full_page_writes` prerequisites. Disabling required durability or bypassing lifecycle must not leave the product advertising the same guarantee. [N01, N10, N17, N25](#sources)

## 2. Conceptual architecture

**The working PG installation may be ahead of agreement. A separate service decision determines whether it may publish or be reused.** It is a disposable speculative representation, not automatically the canonical applied state.

```mermaid
flowchart TD
    C[Client session] --> S[Core admission and snapshot checks]
    S --> B[Native PostgreSQL backends]
    B --> W[Native physical WAL]
    B --> D[Shared buffers and ordinary PGDATA writes]
    W --> R[Raft workers and verified log adapter]
    R <-->|Own AppendEntries and election RPCs| V[Peer Raft workers]
    R --> K[Committed history and complete boundary C]
    K --> P[Mandatory transaction publication barrier]
    P --> B
    K --> F[Normal follower replay gate]
    F --> REDO[Native PG recovery and redo]
    R --> G[Service generation and lifecycle]
    G --> S
    G --> X[Retire divergent installation]
    X -.-> H[Packaged offline repair controller]
    H -.-> D
```

This is one product with multiple processes, not a native PG streaming topology. The local controller performs maintenance while the target PostgreSQL is stopped; it is not another Raft voter or a separate external consensus system. A requirement for literally only the PG executable plus an extension would instead need a new postmaster maintenance facility; a worker cannot remain alive after its owning instance is stopped. This packaging choice needs agreement. [N09, N13, N17](#sources), [product principles](../../project-principles.md)

A history identifies the selected ordered log. An installation generation identifies one installed set of files/runtime state. A service epoch changes when admission is closed or restarted, so old tickets cannot reopen a new service. The durable node incarnation used for timeline allocation is separate and survives ordinary restart/repair. These identities must not be collapsed into a process ID or native TLI.

### State ownership

| Owner | State and responsibility | Survival/reconstruction |
| --- | --- | --- |
| Raft module | Membership, `currentTerm`, `votedFor`, matching history, peer match positions, known commitment | Persist local promises before replies. Reconstruct history; re-establish commitment knowledge after restart |
| WAL adapter | Complete records, entry terms, admissible log end, generation/fork mapping and retention pins | Count only WAL plus interpretation metadata that survives a crash; preserve replaced generations for repair |
| Transaction core | Unresolved decision descriptors, native XID/ProcArray/locks and publication completion | Runtime descriptors are not copied after restart; reconstruct from selected WAL and qualified PG state |
| Service/startup core | Default-closed admission, installation generation, recovery mode and SQL readiness | Shared-memory restart always starts closed. An old production/clean-shutdown flag is not an admission certificate |
| Repair controller | Offline repair/rebuild, installation verification and activation | Durable repair phase/generation; interrupted work remains closed; preserve this node's election identity |

**One history, several positions:**

| Symbol | Meaning; do not substitute another native pointer |
| --- | --- |
| `Hpg` | Complete native WAL tip, including possible private cleanup/recovery records |
| `L` | Complete WAL entries admitted to this Raft log on the identified history/generation; may be below `Hpg` after closure |
| `D` | Locally durable, matching and interpretable admissible prefix; an OS write alone is insufficient |
| `C` | Known committed complete prefix; release requires local coverage and the applicable term/configuration proof |
| `P` | Complete classified prefix of resolved SQL decision publication through `C`; not the maximum published commit LSN |
| `A` | Completed committed follower redo and consensus effects; speculative leader page changes are not this position |
| `E` | Service/writer context: group, installation generation, service epoch, history, writer term and configuration context; not a native PG field |

For this candidate `C ≤ D ≤ L ≤ Hpg` after local reconciliation. Values are comparable only on the same identified history. `P ≤ C`; an open transaction with no decision is not a publication gap. A Raft-committed data record does not commit its SQL transaction. [N05, N10, N23](#sources)

### Storage without automatically adding a second replicated log

Use complete native WAL records as the candidate Raft entries, with term boundaries and snapshot anchors. An exclusive record-end LSN is the Q2/Q5 candidate index; `LSN + 1` is not the next entry. Matching `(term,endLSN)` still needs the Q10 uniqueness/prefix proof; sequential indexes remain a fallback. [N10, N23](#sources), [mapping](../../architecture/raft-state-mapping.md)

Durable election promises, installation phase and term/fork interpretation must survive WAL trimming and PGDATA replacement. They are **node metadata**, not automatically a second replicated command log. Their concrete placement remains a decision: protected core fields require format/tool changes; an extension-owned durable store must be excluded from donor replacement. An unknown file inside PGDATA is not safe merely because it belongs to the extension. Q4's existing-storage preference is preserved. [N17, N22](#sources)

A page checkpoint can include speculative state. It is not a Raft snapshot or permission to compact consensus history. Retention must cover consensus reconstruction, lagging peers, installation recovery and the old target WAL needed by rewind. Native slot caps can invalidate retention; this must produce an explicit recovery/admission decision, not an unnoticed loss of evidence. [N16](#n16)

### Local follower delivery with an own Raft transport

Raft peers transport WAL; the native startup process can still perform redo. In stock code the receiver writes segments, fsyncs, updates its received-TLI/flush watermark and calls `WakeupRecovery`; the recovery availability loop reads `GetWalRcvFlushRecPtr` and can request a native walreceiver. Those are integration dependencies, not an automatic consequence of putting files in pg_wal. [N28](#n28)

In Raft mode, supply a selected-history durable-availability provider from the own adapter, prevent the loop from launching the native inter-node receiver, and keep the apply limit C separate from durable availability D. A new complete durable record and an increase of C must each wake the appropriate wait, even when the other position did not move. Normal apply rechecks history and commitment after wakeup; replacing a generation invalidates prefetched records. Native receiver helpers are internal/static, so reuse requires a verified refactoring/API or equivalent storage adapter, not an assumed extension call to an exported WAL-replay function.

## 3. Ordinary write and publication

**Place the mandatory wait after local commit bookkeeping has left its critical section, before ProcArray publication.** This preserves ordinary page output and avoids holding the checkpoint-start delay across the network wait. It retains a locally committed but unpublished decision, so failure handling is part of the design, not an afterthought.

The verified normal order is `XactLogCommitRecord → XLogFlush → TransactionIdCommitTree → clear DELAY_CHKPT_START / END_CRIT_SECTION → SyncRepWaitForLSN → ProcArrayEndTransaction → callbacks/invalidation/lock release`. Native SyncRep is optional/cancellable; replace or precede that site with an independent mandatory consensus check when Raft is enabled. Do not retain native standby selection as the consensus protocol. [N02–N04](#sources)

The Raft gate must be independent of `synchronous_commit` and `synchronous_standby_names`. With Raft enabled, weaker session settings cannot silently bypass the cluster guarantee: enforce the selected durability contract or reject the unsupported setting. If native commit takes an asynchronous local path, the adapter must still establish durable local coverage before counting this node and releasing K. Remote PostgreSQL replay is not a prerequisite for the ordinary durable quorum acknowledgement. [N02, N04, N10](#sources)

<a id="parallel-commit-publication"></a>

### Concurrent waiting and MVCC visibility control

**Native basis:** `SyncRepWaitForLSN` stores the wait position in `MyProc->waitLSN`, enqueues the backend, releases `SyncRepLock` and waits on its own latch. Multiple backends can wait concurrently. This structure and ordering explain why the lag can exceed one transaction; native SyncRep is not used as the consensus protocol here. [N04](#n04)

In the proposed integration, each backend waits for coverage of its decision after local commit bookkeeping and before `ProcArrayEndTransaction`:

```text
SQL and buffer/page changes
→ COMMIT record and local commitment
→ mandatory Raft barrier: XID stays active, locks remain held
→ decision coverage certified
→ ProcArrayEndTransaction, cleanup and successful COMMIT
```

`GetSnapshotData` accounts for a set of active XIDs, storing them in the snapshot or excluding visibility through its `xmax` boundary. `XidInMVCCSnapshot` checks the range, top-level XID and subxids. Multiple locally committed but still active transactions can therefore remain in progress for snapshots in other sessions; one global XID threshold is insufficient. [N05](#n05)

`HeapTupleSatisfiesMVCC` checks whether the inserting transaction is in progress according to the snapshot before relying on its committed status. The check also applies when the committed hint bit is set. For UPDATE/DELETE, an in-progress `xmax` does not hide the previous version from ordinary MVCC reads. Writing the page does not change this rule. Own changes remain visible under native command-ID rules; established snapshots are not refreshed when other transactions are released. [N05](#n05)

Let `K1 < K2 < K3` be the COMMIT record ends for T1–T3 on one history. With `C < K1`, all three backends wait. Correctly established `C ≥ K2` permits T1 and T2 to complete; T3 waits while `C < K3`. This advances a common prefix rather than independently accepting SQL transactions: data records can be interleaved and committed before their final decisions. C itself is computed under current-term/configuration rules. [Raft §§5.3–5.4](https://raft.github.io/raft.pdf#page=5)

Permission to publish is not publication completion: the scheduler may run T2 cleanup before T1 cleanup. The complete prefix P must account for both decisions; the maximum published LSN is insufficient. Fresh-read barriers are described in [§4](#4-authority-snapshots-and-other-outputs).

**Required limits:** delaying only the client reply does not hold MVCC publication; cancellation and session GUC settings cannot bypass the Raft barrier. Backend death or restart removes the usual protection provided by an active XID, requiring service closure and recovery as specified below. Holding multiple transactions does not provide a general guarantee for non-MVCC outputs. [N04–N09, N26](#sources)

### Proposed decision interface

| Operation | Contract |
| --- | --- |
| `PgRaftRegisterDecision` | Reserve an owner/XID-tree/kind/generation descriptor before the decision record can become visible to the WAL reader. Allocate capacity before critical sections; do not discover exhaustion after local commit |
| `PgRaftDecisionInserted(K)` | Publish the exact complete end and record identity with bounded nonblocking synchronization. A reader must not infer that an unregistered/unknown-end decision has completed |
| `PgRaftAwaitDecision` | Outside page/WAL/ProcArray locks and commit critical sections, wait until this exact decision is covered by `C` on its matching history. Configuration changes and client cancellation cannot mean success |
| `PgRaftPublicationComplete` | Mark completion at an audited native publication/cleanup boundary; advance `P` only across every classified covered decision. Do not advance it merely because one later backend finishes |

The normal sequence is:

1. Admit the statement in a qualified writer generation and obtain any required snapshot barrier. Run native SQL, WAL and page I/O.
2. Reserve the decision descriptor, emit K and do native local durability/status work. The leader's own copy counts only with durable matching WAL/metadata.
3. Raft workers read complete admissible WAL and send it independently of the waiting backend. Eligible peers persist matching entries before success replies; learners/backup clients do not count as voters.
4. Compute commitment under current-term rules and the effective voter configuration, including both majorities in joint mode. Durable copies of an inherited older-term entry alone are insufficient.
5. The mandatory waiter verifies coverage of K, then permits native ProcArray/cleanup progression. MVCC keeps native tuple visibility rules; the writer's earlier own-write semantics are unchanged.
6. Record audited publication completion and allow the durable commit result. A dropped response leaves uncertainty; retry deduplication is a separate protocol.

```mermaid
sequenceDiagram
    participant U as Client
    participant PG as PG backend
    participant R as Raft worker
    participant Q as Eligible peers
    U->>PG: SQL and COMMIT
    PG->>PG: Native changes, WAL K, local flush and status
    Note over PG: Keep XID active; pages may already be written
    R->>Q: Own AppendEntries through K
    Q-->>R: Durable matching entries
    R->>R: Current-term and configuration commit rule
    R-->>PG: Matching committed coverage of K
    PG->>PG: Native publication and cleanup
    PG-->>U: COMMIT completed
```

The descriptor must exist **before WAL insertion can expose K**, not just after `XLogInsert` returns. An independent decoder can see complete WAL while its producer has not yet returned from insertion. Source APIs reserve/copy independently; existing publication-gap research identifies this race. Exact synchronization and resource ownership are implementation obligations. [N02, N10](#sources), [Q18](../../architecture/publication-and-promotion.md#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps)

A concrete completion candidate is the tail of `CommitTransaction` after native cleanup, with the shared decision handle preserved outside the transaction memory context, before resuming interrupts/returning. For prepare, completion must include lock transfer and `PostPrepare_Twophase`; for prepared resolution, include the required resource/state-file cleanup before the tail of `FinishPreparedTransaction`. A failure between native visibility and this bookkeeping closes the generation unless another verified owner can finish it. This deliberately distinguishes heap visibility from full local readiness; `XACT_EVENT_COMMIT` alone is not the final completion point. [N03, N06–N07](#sources)

### Cancellation, process exit and worker failure

**Once local commit happened, ordinary abort is not a safe failure branch.** Native cancellation of SyncRep can continue into ProcArray removal. `shmem_exit` also runs process removal callbacks; a disconnected writer is not necessarily still protecting visibility. [N04, N09](#sources)

The base proposal has two admissible outcomes of the wait:

- **Decision certified:** finish that decision, including after leadership loss if its irrevocable commitment is established. This does not grant permission for new operations on the old leader.
- **Decision unresolved and the backend cannot remain its owner:** atomically close the installation's service generation **before** any exit/cleanup can expose the local outcome, invalidate pending admission/output tickets, and retire/restart the installation in isolation. Do not return through ordinary commit success or announce SQL rollback. Existing readers/consumers must be unable to bypass that closure.

A query cancel can be recorded while the backend remains an unresolved owner; it cannot release the consensus barrier. A forced termination, worker failure or shutdown needs the second branch if no certified completion is possible. The coarse baseline may interrupt all sessions and cause failover/rejoin; this is a substantial UX cost, not claimed production-optimal behavior. A detached resolver retaining ownership could narrow the failure scope, but needs a new ownership-transfer protocol and is not assumed available.

A cached certificate for committed K does not expire when the worker dies or a term changes. Conversely, worker restart or a timeout is not fresh read authority. Detection timeouts affect availability; safety must depend on closed admission and verified decisions. Unexpected backend crashes can use PG's instance-wide crash lifecycle, but native restart must re-enter the default-closed qualification path. [N09](#n09)

### Other transaction paths

**Reuse native bookkeeping, but cover each decision type.** A generic transaction callback does not cover the whole problem.

| Path | Necessary treatment |
| --- | --- |
| Parallel DML | The parallel leader owns the final decision; workers report their WAL end. Preserve this distinction and close the generation on an unresolved owner failure |
| Ordinary abort / subabort before local commit | Native abort may hide ordinary unfinished changes without reconstructing before-images. Do not require quorum for every ordinary rollback merely because data WAL exists. Aborted record/file side effects and the overall log still need the declared history/feature policy |
| Subcommit | Child state belongs to the parent's outcome; no independent SQL commit promise. Cover child XIDs and overflow consistently |
| PREPARE | Track its own WAL end. `EndPrepare` flushes and marks the gxact valid before its wait. Native `locking_backend` prevents concurrent resolution while held, but exit/`PostPrepare_Twophase` can unlock it. Certify before exposing it as a safely resolvable prepared outcome |
| COMMIT PREPARED | Wait on this resolution record before `FinishPreparedTransaction` removes the prepared PGPROC, releases resources and removes state |
| ROLLBACK PREPARED | Also an externally meaningful resolution; protect its own record and cleanup. An unconfirmed abort must not erase the only retained accepted prepare |

The normal wait point is after commit/abort-prepared critical sections, before returning to destructive resolution cleanup. Resolver admission must verify that the prepare belongs to the selected qualified history. If a gxact has become irrevocable locally and its owner exits, native `AtAbort_Twophase` cannot be treated as consensus-aware rollback. [N06–N08](#sources)

`XACT_EVENT_PRE_COMMIT` is before the final ordinary commit record; `XACT_EVENT_COMMIT` follows ProcArray publication. Neither alone can wait on K at the required point. A custom WAL resource manager owns its custom records; it cannot replace the ordinary transaction manager via registration. [N03, N13](#sources)

## 4. Authority, snapshots and other outputs

**Closing new connections alone does not close existing sessions, portals, internal snapshots or output streams.** The integration needs a shared generation-aware service policy, checked at relevant entry and completion boundaries. [N05, N14–N15](#sources)

For a new fresh Read Committed snapshot, including snapshots used to choose write targets:

1. Obtain a current-term quorum-confirmed read barrier with a unique request context; keep its target R fixed.
2. Require selected local history, verified `C ≥ R`, complete decision classification and publication `P ≥ R`.
3. Take the native snapshot and bind its use to the permitted generation. Revalidate transitions so a racing service closure cannot expose unresolved local state.

Do not wait for every open transaction; wait for covered **decisions**. Native independent commits may publish out of WAL order, so `max(published K)` is not P. Later visible decisions beyond R must also be Raft-committed. The candidate promises fresh snapshots under native isolation semantics, not an exact historical WAL snapshot or a silent upgrade to serializable isolation. Repeatable Read/Serializable snapshots already established for a transaction must stay fixed or fail; cursor/portal and parallel execution must inherit the right ticket. [N05, N14](#sources)

A wait for P while holding earlier transaction locks can introduce dependencies. Waiting blindly for a moving target is not a solution. Fix R, track owners and use an explicit retry/cancellation policy for reads that cannot safely progress; post-local-commit writers require the generation-close branch instead of a fabricated abort. Full deadlock/progress integration is not proved here.

**Concrete non-row observation:** when `track_commit_timestamp` is enabled, `RecordTransactionCommit` installs commit timestamp data before the optional wait; `pg_xact_commit_timestamp` reads that store without the same ProcArray-membership check used by `pg_xact_status`. `pg_prepared_xact` lists locally valid gxacts, while resolver ownership is a separate check. Thus an ordinary snapshot gate alone does not filter all transaction metadata above C. Public metadata APIs need certified-outcome filtering/guarding, or an explicit node-local diagnostic contract distinct from a cluster commit promise. Merely wrapping a system view while leaving its underlying function unchanged is not complete coverage. [N02, N06, N26](#sources)

Snapshot selection can precede `ExecutorStart`, and utility/extended-protocol paths need coverage. On the protocol side, an INSERT `CommandComplete` inside an explicit or extended-protocol transaction is not automatically a durable commit acknowledgement. Audit `finish_xact_command`, explicit COMMIT/PREPARE, Sync, error handling and ReadyForQuery; do not put the entire guarantee in `EndCommand`. [N14–N15](#sources)

| Consumer | Candidate policy and remaining obligation |
| --- | --- |
| Leader SQL | Current authority for new work; covered publication for durable outcomes; existing-session/stream generation rules. A stale leader can execute privately before detecting loss but cannot obtain new valid commitment or a fresh quorum read barrier |
| Follower SQL | Disabled locally in the base proposal. Routing/proxying to the leader is a separate client-access design, not implicit local read permission |
| Transaction metadata APIs | Filter/guard committed timestamps and prepared-state exposure by certified outcome, or label supported local diagnostics explicitly. Do not equate every such function with heap MVCC [N26](#n26) |
| Logical decoding | Restrict certified output by selected history and publication coverage; native `DecodeCommit` follows WAL, not the writer's eventual ProcArray removal. Streaming provisional changes and custom plugins need a separate explicit contract |
| Backup / donor | A raw backup can be a private recovery artifact. Certifying it as a Raft snapshot requires its complete PG recovery interval, history and committed coverage; PG success alone is insufficient |
| Background/maintenance writers | Must be associated with the writer generation and excluded from creating public proposals after closure; remaining private cleanup writes are repaired with that installation |

An asynchronous system cannot instantly know about a remote election. Local epoch checks alone are not leader proof. For fresh reads use a proper quorum-read protocol; for new durable write promises use Raft commitment. An operation already safely linearized/committed need not be undone merely because a later leadership change is discovered. [Raft §§5.6, 8](https://raft.github.io/raft.pdf#page=10)

## 5. Lifecycle, restart and new-leader bootstrap

**SQL readiness is stricter than PG production state and stricter than winning an election.** Keep it as an additional default-closed state, with normal client, prepared resolution, backup certification and voting permissions separated.

| State | Permitted work | Exit condition |
| --- | --- | --- |
| CLOSED / VALIDATING | Read local identity/history, learn current term/configuration; no user SQL or unverified durable append acknowledgements | Establish log interpretation, installation compatibility and required recovery/repair plan |
| REPAIRING | Offline repair/rebuild or isolated tool recovery; no voting/client/donor permission | Crash-safe verified generation installed, recipient promises preserved |
| FOLLOWER_READY | Own Raft receive/durable matching; eligible voting; normal committed-only PG redo; no local user SQL | Election wins, selected tip fixed and authority/context recorded |
| LEADER_RECOVERING | Private selected-tip recovery and controlled current-term WAL generation/replication; no user/maintenance SQL | Current-term marker committed, local outcomes recovered/published, branch and authority qualified |
| LEADER_READY | Native SQL/page I/O with mandatory decision/snapshot/output rules | Role/instance closure, uncertain ownership, failure or planned transition |
| CLOSING | No new admitted work; finish only certified outcomes or isolate unresolved work, then stop | VALIDATING/REPAIRING on the next generation; never reopen merely by worker restart |

A repairing former voter is not silently removed from membership; quorum calculation still uses the active configuration. Its term/vote must not be reset. A pristine follower can vote on a verified Raft log before it is a SQL leader; a divergent returning primary stays out under Q11 until its repair/admission conditions hold. Ambiguous or lost voter state requires replacement/reconfiguration, not borrowing a donor's identity.

### Recovery modes need explicit meaning

| Mode | History/replay permission | Why it is distinct |
| --- | --- | --- |
| Normal follower | Compatible base; matching records through C before common apply, including local/archive sources and final promotion reads | Committed-only installation; pending bytes in pg_wal do not authorize redo |
| Private target recovery for repair | Old local branch may be replayed solely to prepare a stopped target for repair; never publish/admit it | Stock pg_rewind can invoke single-user crash recovery. A global always-on committed-only ceiling would obstruct this tool path |
| Private elected-leader bootstrap | Compatible installation; immutable selected complete tip T may exceed known C; contain all effects until certification | Candidate extension of the normal replay rule, specifically the unresolved Q20 problem |

These modes require a durable installation plan and internal lifecycle authorization, not a user-set GUC that happens to pause recovery. Their implementation is proposed. Private work must not manufacture voter freshness from arbitrary PG files or turn its output into a certified snapshot. If it applies a suffix later rejected, that installation needs repair as well. [N09, N11–N12, N17](#sources)

### A concrete startup candidate for Q20

**Source finding:** `StartupXLOG` privately enables WAL insertion with `LocalSetXLogInsertAllowed`, emits necessary recovery/parameter WAL, and only later sets shared `RECOVERY_STATE_DONE`. That interval supplies a candidate controlled writer before ordinary backend WAL insertion. `GetFlushRecPtr` asserts that shared recovery has finished, so an ordinary sender API cannot simply be used unchanged in this interval. [N12](#n12)

Proposed sequence, not a proved patch:

1. Win an eligible election using the entire valid durable candidate log, not just C. Freeze the selected complete tip T and qualify PGDATA; repair/rebuild first if files are from a different branch. Preserve history/term/vote evidence.
2. Close all SQL/consumer admission. In the private bootstrap mode, replay exactly the selected history through T. Prevent the native promotion trigger from consuming additional unselected local/archive records. Abort this attempt on superseding authority; do not turn a wait for proof into EOF.
3. Before generating new-branch WAL, durably bind the writer term/generation, fork parent and selected end. Reserve a native timeline ID that cannot be reused for another branch. Existing `findNewestTimeLine` only probes visible histories; it is not a distributed allocator. The allocation protocol, exhaustion and failed-promotion recovery remain blockers. [N12, N21](#sources)
4. Let the startup process perform necessary native recovery actions. After those actions, while normal writers remain disabled, append a custom current-term certification marker M and call native `XLogFlush(M)` from the startup writer. Include **all** intervening startup WAL, not only M, in the new term's explicit range.
5. Publish an early durable-end notification from that successful startup flush to the Raft worker. The worker reads/replicates complete WAL independently of SQL/recovery completion; it does not call `GetFlushRecPtr` before its precondition or require a normal walsender/SQL connection.
6. A valid current-term majority through M commits the selected inherited prefix and all startup records. Acknowledge local durability/term metadata too. Now qualify recovered outcomes and native PG completion, initialize publication coverage and atomically open service only with current valid authority.
7. On worker failure, a higher term, crash or incomplete marker proof: remain closed, preserve admissible durable entries and monotonic promises, and validate/repair on restart. A missing reply does not authorize deleting M if it actually became committed.

The wait must occur outside `ControlFileLock`, ProcArray locks and WAL insertion critical sections. The exact startup placement around commit-timestamp initialization, control-file publication, KnownAssignedXids cleanup and worker readiness needs an implementation proof. Native `InRecovery=false` in the startup process is not sufficient SQL readiness. [N12](#n12)

**Term-map consequence:** M can follow mandatory startup WAL. A map that learns a term only at M would misclassify preceding new-branch records. The durable first-record ownership/range must exist before emission; M certifies that range. This refines the marker-only reconstruction idea and needs review against Q6/Q8. Assigning all previous bytes to the old term is not a valid shortcut.

**A concrete timeline-allocation option for review:** preassign disjoint numeric residue classes to node incarnations under the existing committed membership/bootstrap metadata, with a fixed namespace stride. Before a fork, the owner durably burns the next value in its class strictly greater than both the parent TLI and its own previously allocated high-water mark. Never reassign a retired class; exhaustion or lost allocation state closes promotion. This keeps IDs distinct even when another node's failed promotion history is missing, without equating TLI to Raft term or requiring a new allocation quorum during startup. The descriptor must be outside donor rollback and available before a node becomes an eligible future leader.

This is a proposed allocation scheme, not stock PG behavior or a completed proof. Native TLI is 32-bit and ancestry IDs must increase; disjoint contiguous ranges alone are insufficient when a later parent is above a node's range. Nonadjacent IDs also require explicit Raft-selected recovery targets and review of native `latest` discovery: `findNewestTimeLine` stops at a missing next history. Membership replacement, finite namespace capacity, restore and compatibility with ordinary PITR need acceptance before selecting this option. [N21, N27](#sources)

**Status of Q20:** a concrete code location and dependency-breaking interface have been identified. Safe containment of private replay, crash-safe term/fork mapping, unique timelines and the exact implementation are still unproved. A separate consensus no-op/intent before PG promotion is an alternative, but changes the “one complete PG record per entry” mapping and its durable representation; it is not a free property of native WAL.

## 6. Rejoin, physical repair and retention

**Treat selection of the Raft log and repair of the PG installation as coordinated but distinct tasks.** Rewriting log bytes cannot repair already modified heap/index/pg_xact; copying a donor's PGDATA cannot be allowed to overwrite this voter's promises.

1. **Close and preserve.** Freeze public proposal/admission for the old writer generation. Preserve the highest admissible durable log, its term map, old PG WAL needed for repair, timeline ancestry and installation state. Concurrent old cleanup may extend Hpg privately; it must not silently become new Raft proposals under the replacement term.
2. **Compare qualified histories.** If the installation is a verified compatible ancestor and all required WAL exists, catch up. A process restart or different TLI alone does not require rewind. Equality of current WAL bytes alone does not prove compatible pages/status if the installation previously executed another suffix.
3. **Repair/rebuild offline.** Use Q11's stopped-target rewind only with supported ancestry and prerequisites; otherwise restore a qualified base. The packaged controller keeps the instance out of client/voting service while its worker is absent.
4. **Coordinate log replacement.** Native pg_rewind copies WAL/control/other files as well as selected data blocks. Freeze Raft acknowledgements that depend on the files being replaced, preserve irreplaceable log/election evidence and commit the new installation generation crash-safely. Staging copies are physical representations/evidence, not automatically a second independently replicated log.
5. **Recover and re-admit.** Interpret backup_label/minRecoveryPoint and selected WAL consistently. A live rewind source can require replay through its insertion position, possibly ahead of currently known C; wait for proof covering the required history or choose a donor/copy with a certified interval. Do not advertise a normal follower generation while it still needs uncertified replay. Preserve retained data until activation and crash recovery are unambiguous. [N16–N18](#sources)

Stock rewind checks compatible system/control/catalog versions and stopped target state; checksums or `wal_log_hints`, plus `full_page_writes`, must satisfy its prerequisites. It skips rewind for equal timeline IDs without bytewise comparison. It scans target WAL from a preceding checkpoint to identify blocks; deleting that WAL first can destroy the repair path. Its single-user cleanup can replay the old branch and create more local effects; those remain repair input, not admitted state. [N17](#n17)

The tool's preparation helper explicitly launches single-user PG with `-F` and empty SQL input; its final synchronization is separate. This exception is acceptable only inside the private, non-voting repair workflow: its unsynced writes cannot be counted as new durable Raft appends. Do not reopen on a `--no-sync` repair result; installation must establish its own durable completion before activation. A blanket startup rule that rejects all such private work without providing an alternative would break stock rewind integration. [N17](#n17)

The private helper must still load handlers for any custom WAL records it reads, while elections, counted append replies and client admission remain disabled. Preparing the target is not a second live instance of the voter. [N13, N17](#sources)

**Durable promises:** protect node ID, highest accepted term and vote across donor copying, restore and interrupted repair. Keep them outside the replacement set or add verified preserve/restore support to the core/tools. PG control fields are not an extension padding API; changing their format and protecting them from rewind is work. Retain the voted identity until an explicit membership replacement if evidence is lost. A previously counted durable append must remain interpretable after restart, or the node stays unavailable rather than voting from an invented shorter log. [N17, N22](#sources)

**Checkpoint remains native for page persistence.** The integration changes retention/qualification, not the rule allowing dirty pages to be written. Protect consensus reconstruction anchors, required term/membership metadata and repair intervals independently of local checkpoint advancement. Resource exhaustion can require stopping admission or rebuilding a replica; losing the only retained committed history is not an acceptable “retention policy”. Backup success must not mark a speculative live-leader image as a committed snapshot without certification. [N16, N18](#sources)

## 7. Concrete PostgreSQL integration inventory

**The table identifies enforcement responsibilities and candidate locations, not a proved minimum number of hooks.** Ordinary access-method/page-write algorithms remain unchanged. Core support is expected at the boundaries below; an extension can own networking and custom records without covering those boundaries automatically.

### Locations and existing behavior

| ID | Requirement; source location | Existing mechanism | Proposed change / ownership |
| --- | --- | --- | --- |
| I01 | Ordinary decision: `xact.c::RecordTransactionCommit` [N02](#n02) | WAL, flush/status, optional wait, then end-LSN reset | Register/expose K and independently mandatory `PgRaftAwaitDecision` after critical-section end, before reset/return |
| I02 | Publication: `CommitTransaction`, `procarray.c::ProcArrayEndTransaction` [N03, N05](#sources) | Native XID removal, callbacks/invalidation/lock cleanup | Non-bypassable qualified release and audited completion bookkeeping for P; registration before decision WAL exposure |
| I03 | Prepare: `twophase.c::EndPrepare`, `LockGXact`, `PostPrepare_Twophase` [N06](#n06) | Durable valid gxact with native owner lock | Prepare certificate, resolver-admission check and failure-safe ownership before unlocking/advertising completion |
| I04 | Resolution: `RecordTransactionCommitPrepared`, `RecordTransactionAbortPrepared`, `FinishPreparedTransaction` [N07](#n07) | Status update, optional wait, ProcArray removal and destructive cleanup | Mandatory own-decision barrier for both outcomes before resource/file release |
| I05 | Abort/parallel/subtransactions: `xact.c` [N08](#n08) | Native abort trees, parallel owner report and child resource semantics | Distinguish ordinary abort from an irrevocable local decision; carry decision ownership/tree without replacing MVCC |
| I06 | Failure lifecycle: `ProcessInterrupts`, `shmem_exit`, `RemoveProcFromArray`, postmaster crash handling [N09](#n09) | A backend can exit; instance crash handling can stop/restart others | Close shared service generation before unsafe cleanup; isolated restart; no success/unpublished local commit through cancellation |
| I07 | SQL/read admission: postmaster, `PostgresMain`, `PortalStart`, snapshot APIs [N05, N14–N15](#sources) | Connection states and native snapshots; existing sessions remain active | Default-closed role/generation checks and fixed quorum-read/publication ticket before relevant snapshots, including write selection |
| I08 | Log adapter: `XLogInsertRecord`, reader, insertion/flush APIs [N10, N23, N28](#sources) | Reserve/copy/flush positions; native WAL has no Raft term field | Complete admissible generation-bound entries, early descriptor visibility and startup durable-end notification; own RPC transport |
| I09 | Redo: `PerformWalRecovery`, `ApplyWalRecord`, final promotion reads [N11](#n11) | Common apply and local/archive/stream sources | Enforce normal committed-only mode and separate authorized private modes; invalidate stale prefetched records on history change |
| I10 | Bootstrap: `StartupXLOG` before shared recovery completion [N12](#n12) | Startup-only WAL writer, recovery WAL, then global production state | Owned current-term startup range, marker M/flush, independent quorum wait and separate SQL-ready transition |
| I11 | Branch identity: `timeline.c::findNewestTimeLine`, startup fork [N12, N21](#sources) | Next visible TLI and history file | Durable globally unique branch reservation compatible with native tools; fail closed on ambiguity/exhaustion |
| I12 | Retention: checkpoint `KeepLogSeg`, slot invalidation [N16](#n16) | Local redo/slot/size horizons and WAL recycling | Consensus/snapshot/repair pins and durable anchor coordination; page flushing still native |
| I13 | Repair/install and local promises: pg_rewind/controller/control metadata [N17, N22](#sources) | Offline physical repair and source recovery | Crash-safe maintenance controller, no concurrent log ACKs on replaced files, voter-state protection and qualified activation |
| I14 | Outputs/feature boundaries: protocol, decoding, backup, relmap, sequences [N15, N18–N20, N24](#sources) | Several paths bypass ordinary heap-reader publication | Explicit output/admission contracts or reject unsupported features before irreversible work |
| I15 | Transaction metadata: `pg_xact_commit_timestamp`, `pg_prepared_xact`, `pg_xact_status` [N26](#n26) | Different native active-XID/validity checks; not uniformly snapshot-filtered | Qualify/filter public outcomes at the actual getters, or enforce explicitly local diagnostic semantics; audit cached/indirect calls |

### Contracts, lock restrictions and unresolved evidence

| IDs | Inputs / call contract | Lock and failure restrictions | Feasibility / remaining proof |
| --- | --- | --- | --- |
| I01–I02 | Group/history/generation, decision kind, XID tree, exact K, valid committed coverage, pending owner | Allocate before critical work; publish descriptor without blocking; network wait after critical section; no network under ProcArray/WAL locks | Core location exists; race-free registration, P completion and failure transitions are proposed, not implemented |
| I03–I05 | Prepare/resolve identity and own WAL end, native owner and child/parallel state | Do not wait under TwoPhaseStateLock or erase an unresolved accepted prepare; ordinary pre-decision abort is not the same case | Native queues/locks reusable; callbacks alone miss prepared resolution and the final ordinary commit position |
| I06–I07 | Generation closure/read ticket, authority context, R, classification and P, portal/isolation state | An unresolved backend cannot exit into an open installation. Do not silently refresh fixed snapshots or wait forever on a barrier dependent on held locks | Needs core-wide lifecycle/read integration; registered exit callbacks alone do not prove every crash path is covered |
| I08–I11 | Complete record identity/term, admissible end, durable local end, selected T, reserved fork, M and election/configuration proof | No quorum wait under insertion/content/ControlFile locks. Do not use APIs before startup preconditions. On superseding term preserve irrevocable records and close readiness | Workers/custom rmgr are native extension mechanisms; startup/redo/fork contracts require core support and an unproved crash-safe metadata protocol |
| I12–I13 | Snapshot/reconstruction/repair intervals and generation manifest; local term/vote that cannot roll back | Repair target stopped; no counted ACK on files being rewritten; never delete indispensable evidence merely to meet a size cap | Native repair/file I/O reusable; metadata placement, unique TLI and controller packaging remain decisions |
| I14–I15 | Consumer type, certified history/recovery interval, provisional-vs-durable result contract | No generic blocking wait added inside sequence/relmap critical sections. Stop/reject unsupported paths before they create uncontained external effects | Unrestricted PG compatibility is not established by this study; feature-specific patches/audits remain necessary |

## 8. Static scenario walkthroughs

**These are deductions about the candidate contracts, not tests of an implemented cluster.** Each pass result is conditional on the specified core enforcement and correct Raft. Fixed voter sets are assumed unless membership is explicitly involved.

| Scenario | Log / local PG; Raft knowledge | Client and permitted work | Preservation / reconciliation; missing proof |
| --- | --- | --- | --- |
| Normal commit | K local/durable, pages may be written; current-term quorum yields C≥K | Native publication after certificate, then durable commit result | Matching-prefix/decision registration and publication implementation must hold |
| Quorum reached, response lost | K irrevocable even if another node has not learned C | Outcome unknown to client; retry cannot assume abort | Future leader preserves K; deduplication/outcome lookup is separate |
| No quorum, local commit record | C<K, pg_xact can be committed, XID still active | Wait without success; if owner cannot remain, close generation and stop | Keep log evidence; chosen history may retain K or reject it; no ordinary abort of local committed XID |
| Pages and pg_xact saved | PGDATA/status beyond C; native checkpoint can finish | Not a trusted donor or automatically ready after restart | Reuse only after compatibility proof or repair/rebuild, including the pg_xact counterexample in the prior study |
| Cancel / backend termination in wait | K may be irrevocable locally but not known committed | Cancel cannot release barrier. Termination with unresolved ownership closes installation before cleanup; connection outcome unknown | Atomic closure/exit/output coverage is a critical unproved obligation |
| Leader loses authority, PG alive | Old generation may still hold dirty state and produce private cleanup WAL | No new leader-authorized operations; certified old outcomes can finish; old sessions otherwise end under closure | Freeze admissible log history, stop old installation and apply Q11 if divergent; no live memory rollback claimed |
| Crash/restart | Native recovery can restore local committed status without Raft proof | Start closed; early worker validates log/election metadata | Qualify state before service; private tool recovery is allowed only as repair input |
| New leader chooses conflicting suffix | Committed prefix fixed; former primary may contain rejected pages/status | New leader serves only after its bootstrap conditions; old copy stays out | Preserve old evidence, repair/rebuild old copy before re-admission; no automatic truncate-and-replay shortcut |
| Compatible uncommitted suffix survives | Selected log contains it; old copy compatible | It can become committed through current-term M and be exposed afterward | Check entire physical compatibility, not just absence of current WAL differences |
| Old primary returns after checkpoint | Old redo/control/status and retention may have advanced | No admission from clean-shutdown flag alone | Target WAL/history retained; rewind if supported, otherwise qualified rebuild |
| Failure during repair/rebuild | Partial copied pages/control/WAL generation | No votes, client SQL or certified donor role; restart installer in closed state | Durable install protocol must recover one verified generation and preserve local promises |
| Older-term entry on majority | Figure 8(c): copied old entry, no current-term certification yet | Elected node remains LEADER_RECOVERING; no SQL commit publication based on that copy count | M in current term must obtain applicable quorum; on failure selected suffix can still change; private generation may need repair |
| Worker dies or stalls | Previously committed C remains valid; no new proof should be invented | Complete proven decisions where safe; fresh reads/new writes wait/fail; uncertain owner triggers closure | Transport/control resources must be independent of held SQL locks; timeout is not commitment |
| PREPARE or prepared resolution interrupted | Native gxact/status may exist or have changed before optional wait | Do not expose an unconfirmed prepare as safely resolvable or remove accepted prepared state on unconfirmed resolution | Separate prepare/commit-prepared/abort-prepared barriers and exit handling required |

## 9. Alternatives, cost and supported contract

**The basic trade-off is keep fast native page processing and pay for service/repair boundaries.** No throughput or latency numbers are claimed.

| Candidate | Native leader execution | Integration and evidence burden | Failover/rejoin and administration |
| --- | --- | --- | --- |
| Main: extension consensus + core boundaries + offline controller | Preserved; no pre-quorum page-write ban | Explicit wait/publication, lifecycle, startup, retention and feature contracts | New leader can serve independently of old-node repair; old copy incurs stop/scan/copy/replay cost and possible session loss |
| Fully built into core | Same data-path premise | Same guarantees; more control of startup/postmaster/control formats, larger maintenance/upstream surface | Could internalize maintenance lifecycle; still needs repair/identity/fork proof |
| Stock PG extension with ordinary SyncRep only | Native execution preserved | Examined callbacks/waits do not establish mandatory publication, recovery and exit coverage | Cannot claim complete Raft guarantee from those mechanisms |
| Rebuild-only first repair policy | Preserved | Simpler fork-specific repair selection, but still needs branch/log/identity and donor correctness | Potentially more transfer/I/O; changes Q11 preference and needs explicit agreement, not silently selected |
| Private elected-tip bootstrap vs independent pre-promotion certification entry | Both can preserve native leader execution | First uses startup gap with explicit term ranges; second changes entry/storage mapping | Compare startup availability with stable majority, failed promotions and retained histories; neither is proved by existence of one function |

### Feature admission

| Feature | Candidate contract / boundary |
| --- | --- |
| Ordinary logged heap/B-tree DML | Main path; own uncommitted reads and ordinary transaction isolation remain native. Still requires complete integration/proof |
| Prepared transactions | Include only with all three barriers and state/ownership handling. Otherwise reject before PREPARE, not after durable state exists |
| DDL, catalogs, relation map/file operations | Do not claim generic safety from the heap commit gate. `AtEOXact_RelationMap(true)` can run before `RecordTransactionCommit`; direct storage and invalidation need per-operation containment. Unsupported operations must be rejected before work |
| Sequences | Non-MVCC shared effects, cached values and WAL prelogging differ from row publication. Define when returned values/`setval` effects require coverage; native gaps are not a guarantee of durable externally used values. A sequence barrier must not simply block inside its critical section |
| Unlogged/temp objects | No automatic durable Raft promise; decide supported session-local behavior and loss semantics explicitly |
| Logical decoding, backups, user extensions and external effects | Enable only under audited output/donor contracts. A physical repair cannot retract a completed external action |
| Repeatable Read/Serializable, cursors and parallel execution | Preserve established isolation/snapshot ownership; no silent cross-node transaction transfer or snapshot refresh. Prove generation/admission inheritance |

Source facts about these exceptions: [N08, N14–N15, N18–N20, N24](#sources). This is a coverage boundary, not a claim that existing users never need these features. Product goals require expanding and auditing this set before general deployment.

Resource/backpressure remains necessary even with native eviction: no quorum can accumulate WAL, pending decisions and locked transactions. Reserve bounded descriptors and consensus transport/control capacity before irreversible work; stop new admission on a resource threshold. A waiter must not hold locks the Raft worker requires to establish C. Checkpoints may proceed, but retention may grow. Graceful shutdown cannot bypass unresolved barriers; whole-instance closure permits isolated stop/repair instead. Measure commit latency, time to safe new service and time to restored redundancy separately.

## 10. Decision alignment and remaining proof

**This study proposes a concrete integration direction, not a completed Raft correctness proof or a silently accepted architecture.**

| Existing item | Relationship / proposed clarification |
| --- | --- |
| Q1–Q5, Q7–Q10 native WAL candidate | Preserve ordinary headers and complete-record payload. Durable term ranges, generation-qualified ends and metadata placement still need implementation/prefix proof |
| Q6 and Q20 | M before client writes is preserved. Private selected-tip redo and startup term ownership preceding a trailing M are new explicit candidate details requiring review; ordinary committed-only replay is not silently weakened |
| Q11 | Offline repair/rebuild of a divergent former primary remains the baseline. Packaged controller and retained voter state make its lifecycle/ownership cost explicit |
| Q14 page-write prevention | Not selected under this task's fixed premise; remains a separate research alternative |
| Q16/Q17 speculative follower SQL | Not assumed. Base follower SQL is closed and normal replay committed-only; broader speculative followers need the same reconciliation obligations |
| Product own-Raft transport | No native PG inter-node sender/receiver pipeline proposed. Local storage/redo and maintenance tools can be reused. Controller packaging needs agreement against any stricter “PG executable only” interpretation |

For a database not participating in Raft, keep the original PG paths. Disabling barriers is not an ordinary per-session option for a live member. A standalone/PITR export needs explicit isolation from the live voting identity, while custom WAL handlers may still be needed to read the retained history. Compatibility with Raft disabled and controlled decommission/export are separate checks. [N13](#n13)

Specific obligations that block an unconditional guarantee:

1. **Log refinement:** crash-safe admissible-prefix/term/generation interpretation, matching-key uniqueness, snapshot/configuration reconstruction and preservation of counted appends through replacement.
2. **Observation:** every publication, owner exit, snapshot and supported output path must obey an atomic generation/decision protocol. Prove that closure cannot race with visibility or resource release to expose an unconfirmed outcome.
3. **Recovery/fork:** private-bootstrap containment, exact selected tip, earliest current-term ownership, unique native timeline allocation, early durability notification and restart at every startup boundary.
4. **Installation:** qualified donor interval, target WAL availability, interrupted rewind/rebuild recovery, crash-safe activation and monotonic voter promises outside copied state.
5. **Progress:** finite resources, publication-gap ownership, read/DDL lock dependencies, worker death, prolonged quorum loss and shutdown. A safety fallback that frequently restarts the leader may fail the UX goals.
6. **Feature coverage:** prepared paths and non-MVCC/DDL/external effects must either have mechanisms or an enforced pre-execution support boundary. Unrestricted PostgreSQL behavior is not proved.

Under these conditions, rejected bytes belong to a retired installation and cannot affect the newly admitted state. Native leader memory/page writes are then compatible with the architecture. A wait at one function, a successful pg_rewind invocation or a clean shutdown alone establishes none of the complete argument.


<a id="sources"></a>

## 11. Sources and reproduction

All code references below use the pinned commit. Reproduce the static trace by checking out `REL_18_7`, verifying its SHA, and following the listed functions. The source checkout was not modified. PGiraffe contracts and state machines in this document remain proposals.

<a id="n01"></a>

**N01. Native execution and page output:** [heapam.c:2139](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2139), [heapam.c:2250](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam.c#L2250), [nbtinsert.c:1280](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L1280), [bufmgr.c:2354](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L2354), [bufmgr.c:4371](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4371), [bufmgr.c:4393](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/buffer/bufmgr.c#L4393).

<a id="n02"></a>

**N02. Ordinary commit record, status, wait and LSN reset:** [xact.c:1316](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1316), [xact.c:1446](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1446), [xact.c:1506](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1506), [xact.c:1518](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1518), [xact.c:1546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1546), [xact.c:1567](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567), [xact.c:1573](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1573).

<a id="n03"></a>

**N03. Commit publication and cleanup:** [xact.c:2296](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2296), [xact.c:2361](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2361), [xact.c:2381](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2381), [xact.c:2405](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2405), [xact.c:2423](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2423), [xact.c:2453](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2453), [xact.c:2468](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2468), [xact.c:2522](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2522).

<a id="n04"></a>

**N04. Optional wait, backend queue, cancellation and irrevocable local commit:** [syncrep.c:148](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L148), [syncrep.c:178](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L178), [syncrep.c:245](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L245), [syncrep.c:268](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L268), [syncrep.c:300](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L300), [syncrep.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L317), [syncrep.c:964](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L964), [xact.c:1802](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1802).

<a id="n05"></a>

**N05. ProcArray and native MVCC visibility:** [procarray.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L667), [procarray.c:731](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L731), [procarray.c:2175](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2175), [procarray.c:2247](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2247), [procarray.c:2324](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/procarray.c#L2324), [heapam_visibility.c:960](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L960), [heapam_visibility.c:1063](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L1063), [heapam_visibility.c:1080](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L1080), [heapam_visibility.c:1129](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/heap/heapam_visibility.c#L1129), [snapmgr.c:1905](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L1905), [nbtinsert.c:210](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/nbtree/nbtinsert.c#L210).

<a id="n06"></a>

**N06. PREPARE and gxact ownership:** [twophase.c:295](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L295), [twophase.c:305](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L305), [twophase.c:345](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L345), [twophase.c:553](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L553), [twophase.c:1144](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1144), [twophase.c:1210](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1210), [twophase.c:1256](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1256), [xact.c:2710](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2710), [xact.c:2774](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2774), [xact.c:2819](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2819).

<a id="n07"></a>

**N07. Prepared resolution and destructive cleanup:** [twophase.c:1489](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1489), [twophase.c:1553](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1553), [twophase.c:1578](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1578), [twophase.c:1654](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1654), [twophase.c:1671](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L1671), [twophase.c:2398](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2398), [twophase.c:2411](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2411), [twophase.c:2486](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2486), [twophase.c:2499](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L2499).

<a id="n08"></a>

**N08. Abort, children and parallel owner:** [xact.c:1764](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1764), [xact.c:1861](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1861), [xact.c:2397](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2397), [xact.c:2827](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2827), [xact.c:5125](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5125), [xact.c:5240](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L5240), [parallel.c:1593](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/parallel.c#L1593).

<a id="n09"></a>

**N09. Connection admission, interrupts, exits and instance crash:** [postmaster.c:1810](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L1810), [postmaster.c:2700](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L2700), [postmaster.c:2785](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/postmaster.c#L2785), [postgres.c:3303](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L3303), [ipc.c:229](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/ipc.c#L229), [ipc.c:245](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/ipc/ipc.c#L245), [proc.c:592](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/lmgr/proc.c#L592), [proc.c:911](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/lmgr/proc.c#L911).

<a id="n10"></a>

**N10. WAL reservation, completion and flush APIs:** [xlog.c:747](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L747), [xlog.c:859](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L859), [xlog.c:908](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L908), [xlog.c:1506](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L1506), [xlog.c:2777](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L2777), [xlog.c:6533](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6533), [xlog.c:9479](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9479), [xlog.c:9511](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9511).

<a id="n11"></a>

**N11. Common recovery apply and native replay limits:** [xlogrecovery.c:796](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L796), [xlogrecovery.c:1830](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1830), [xlogrecovery.c:1856](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1856), [xlogrecovery.c:1873](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1873), [xlogrecovery.c:1943](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L1943), [xlogrecovery.c:2625](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2625), [xlogrecovery.c:3667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3667), [xlogutils.c:445](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogutils.c#L445).

<a id="n12"></a>

**N12. Startup-only writer before global recovery completion:** [xlog.c:5984](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5984), [xlog.c:6015](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6015), [xlog.c:6109](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6109), [xlog.c:6138](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6138), [xlog.c:6145](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6145), [xlog.c:6159](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6159), [xlog.c:6172](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6172), [xlog.c:6195](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6195), [xlog.c:6221](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6221), [xlog.c:6318](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6318), [xlog.c:6423](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6423), [xlog.c:6533](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6533).

<a id="n13"></a>

**N13. Preloaded workers, callbacks and custom WAL managers:** [xact.h:128](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xact.h#L128), [xact.h:493](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xact.h#L493), [bgworker.h:76](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/postmaster/bgworker.h#L76), [bgworker.c:651](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/postmaster/bgworker.c#L651), [rmgr.c:105](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/rmgr.c#L105), [test_custom_rmgrs.c:41](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/test/modules/test_custom_rmgrs/test_custom_rmgrs.c#L41).

<a id="n14"></a>

**N14. Snapshots before executor and fixed snapshot ownership:** [postgres.c:1162](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1162), [pquery.c:483](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/pquery.c#L483), [snapmgr.c:271](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L271), [snapmgr.c:321](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L321), [snapmgr.c:353](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L353).

<a id="n15"></a>

**N15. Simple and extended protocol completion:** [postgres.c:1012](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1012), [postgres.c:1298](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1298), [postgres.c:1337](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1337), [postgres.c:2112](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2112), [postgres.c:2301](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2301), [postgres.c:2332](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2332), [postgres.c:2830](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L2830), [postgres.c:4691](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L4691), [dest.c:169](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/dest.c#L169), [dest.c:256](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/dest.c#L256).

<a id="n16"></a>

**N16. Checkpoint, SLRU persistence and WAL retention:** [xlog.c:6636](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6636), [xlog.c:7289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7289), [xlog.c:7367](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7367), [xlog.c:7546](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7546), [xlog.c:7991](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L7991), [slot.c:1235](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/slot.c#L1235), [clog.c:937](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/clog.c#L937), [slru.c:893](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/slru.c#L893).

<a id="n17"></a>

**N17. Rewind, local recovery, fork checks and copied state:** [pg_rewind.c:321](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L321), [pg_rewind.c:373](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L373), [pg_rewind.c:431](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L431), [pg_rewind.c:462](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L462), [pg_rewind.c:488](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L488), [pg_rewind.c:555](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L555), [pg_rewind.c:704](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L704), [pg_rewind.c:735](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L735), [pg_rewind.c:1131](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L1131), [pg_rewind.sgml:96](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L96), [pg_rewind.sgml:394](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L394), [pg_rewind.c:1171](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L1171), [file_ops.c:317](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/file_ops.c#L317).

<a id="n18"></a>

**N18. Backup copy and required recovery end:** [basebackup.c:237](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L237), [basebackup.c:410](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L410), [basebackup.c:661](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/backup/basebackup.c#L661), [xlog.c:9158](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9158), [xlog.c:9283](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9283), [xlog.c:9297](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L9297).

<a id="n19"></a>

**N19. Logical decoding commit path:** [decode.c:88](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L88), [decode.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L667), [decode.c:734](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/logical/decode.c#L734).

<a id="n20"></a>

**N20. Relation map and direct storage beyond heap publication:** [xact.c:2361](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L2361), [relmapper.c:541](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/cache/relmapper.c#L541), [relmapper.c:889](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/cache/relmapper.c#L889), [storage.c:122](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L122), [storage.c:289](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L289), [storage.c:673](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/catalog/storage.c#L673), [bulk_write.c:242](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L242).

<a id="n21"></a>

**N21. Native timeline ID selection:** [timeline.c:264](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L264), [xlog.c:5981](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L5981), [xlog.c:6015](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L6015).

<a id="n22"></a>

**N22. Local control formats and durable file helpers:** [pg_control.h:30](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/catalog/pg_control.h#L30), [pg_control.h:241](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/catalog/pg_control.h#L241), [fd.c:779](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/file/fd.c#L779), [pg_rewind.c:638](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/bin/pg_rewind/pg_rewind.c#L638), [pg_rewind.sgml:394](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/pg_rewind.sgml#L394).

<a id="n23"></a>

**N23. Physical record headers and decoded boundaries:** [xlogrecord.h:41](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogrecord.h#L41), [xlogreader.h:199](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogreader.h#L199), [xlog.c:1120](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlog.c#L1120).

<a id="n24"></a>

**N24. Non-MVCC sequence state and cached/prelogged values:** [sequence.c:635](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L635), [sequence.c:680](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L680), [sequence.c:816](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L816), [sequence.c:834](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L834), [sequence.c:957](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L957), [sequence.c:1024](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/sequence.c#L1024).

<a id="n25"></a>

**N25. WAL completeness at replica level:** [xlog.h:109](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlog.h#L109), [rel.h:632](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/utils/rel.h#L632), [bulk_write.c:130](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/storage/smgr/bulk_write.c#L130).

<a id="n26"></a>

**N26. SQL-visible transaction metadata: different checks:** [xact.c:1476](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1476), [commit_ts.c:274](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L274), [commit_ts.c:397](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L397), [commit_ts.c:464](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/commit_ts.c#L464), [twophase.c:667](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L667), [twophase.c:754](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/twophase.c#L754), [xid8funcs.c:640](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/xid8funcs.c#L640), [xid8funcs.c:663](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/xid8funcs.c#L663).

<a id="n27"></a>

**N27. Timeline ID width and native ancestry constraints:** [xlogdefs.h:60](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/include/access/xlogdefs.h#L60), [timeline.c:171](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L171), [timeline.c:191](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L191), [timeline.c:264](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/timeline.c#L264), [xlogrecovery.c:2428](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L2428).

<a id="n28"></a>

**N28. Receiver persistence, availability watermark and recovery wakeups:** [walreceiver.c:976](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L976), [walreceiver.c:1071](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1071), [walreceiver.c:1094](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L1094), [walreceiverfuncs.c:246](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiverfuncs.c#L246), [walreceiverfuncs.c:336](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiverfuncs.c#L336), [xlogrecovery.c:3918](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3918), [xlogrecovery.c:3951](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L3951), [xlogrecovery.c:4569](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L4569).

Primary references: [Raft specification](https://raft.github.io/raft.pdf), [background workers](https://www.postgresql.org/docs/18/bgworker.html), [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html), [logical decoding](https://www.postgresql.org/docs/18/logicaldecoding-explanation.html).
