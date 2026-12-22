# neondatabase/neon: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `fa504217c61bbcaf5c512d75830564541f917f8f`. Focused source review; complete lifecycle audit remains unfinished.

## Scope and state

Paxos-derived WAL acceptor/proposer protocol, not vanilla Raft. Compute executes PG SQL; walproposer sends raw physical WAL to safekeepers; pageserver materializes committed history. Stable control file holds term/generation/history and horizons, separate from WAL. no_sync disables durability and must be excluded from a durable-quorum claim. PostgreSQL16 dependency is exact gitlink a42351fcd41ea01edede1daed65f651e838988fc; the earlier fetch contained selected files; a separate complete source copy of that revision is now available, without a build.

Sources: [safekeeper/src/control_file.rs:195–230](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

## Vote, ancestry and restart

Vote flushes received WAL, persists higher term before reply, and returns term history plus durable end. Elected validates common history and refuses truncation below committed LSN; physical truncate happens before adopting/persisting proposer history. PhysicalStorage::new scans valid end-of-WAL from persisted commit boundary, initializes flush to that end under the startup-directory-fsync assumption, and starts with truncation pending. truncate_wal resets volatile cursors, marks pending, removes later segments, zeroes suffix, syncs file, then clears pending. Error leaves writes prohibited; startup sets pending again, and Elected must clean before Append. Thus interrupted truncation is retried rather than treating dirty suffix as a clean append target. This protects WAL storage, not a compute heap that replayed a rejected suffix.

Sources: [safekeeper/src/safekeeper.rs:1052–1088](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [safekeeper/src/safekeeper.rs:1134–1259](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259), [safekeeper/src/wal_storage.rs:165–224](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224), [safekeeper/src/wal_storage.rs:526–598](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598).

## Append, commitment, materialization

Append checks generation/term/sequential position before writing; flush-required reply follows storage flush. Batched no-flush ingestion is distinct from durable feedback. update_commit_lsn takes max known certificate then min(local flush); crossing cached term_start forces control flush, otherwise persisted commit may lag in-memory commit until periodic persistence. Restart can recover accepted WAL beyond old certificate and must learn commitment again. Proposer quorum ignores feedback below current term start; joint generation computes both set quorums and takes minimum. Ordinary WAL sender caps at commit_lsn; recovery serving may expose flush_lsn for protocol repair. These are different consumers and must not be conflated.

Sources: [safekeeper/src/safekeeper.rs:1262–1385](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385), [pgxn/neon/walproposer.c:1988–2035](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035), [safekeeper/src/send_wal.rs:707–735](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## PG visibility, reads, membership and clients

walprop_pg_process_safekeeper_feedback maps quorum commitLsn to write/flush; pageserver disk_consistent_lsn maps to apply. ProcessStandbyReply releases native SyncRep waiters, and promote configures walproposer as synchronous standby. Ordinary synchronous PG16 commit waits before ProcArrayEndTransaction. This is not a request-bound SQL ReadIndex or proof for canceled/disabled waits and old snapshots. The addenda below trace selected-LSN compute/basebackup, pageserver publication stages and retention holds; complete controller generation transitions, host-pause fencing and SQL authority composition remain open. Their absence from this narrow proof is not evidence that production Neon lacks them. Lost reply and SQL retry identity remain separate client obligations.

Sources: [pgxn/neon/walproposer_pg.c:2159–2203](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [compute_tools/src/compute_promote.rs:90–105](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| Control; safekeeper | Durable rename unless no_sync | Term/history/generation; stable | Control load; no SQL snapshot |
| WAL segments; storage | Flush ACK after sync | Sequential append; selected suffix truncate | find_end_of_wal; pending truncate |
| inmem commit_lsn; timeline | Periodic/control term-crossing flush | Monotonic within process | May restart at older persisted certificate |
| Pageserver materialization | Batch, local layer sync and remote upload are separate stages | last_record → disk-consistent → remote consistency are not one write | Selected-LSN bootstrap traced; complete remote/controller recovery composition open |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| Stable term → control file | Durable rename unless no_sync; established|
| Accepted WAL → flush ACK | Write/record/flush distinct; established normal path|
| Crash during truncate → pending flag | Set on boot and error, clean before writes; established|
| Commit certificate → pageserver | Serving cap, batch, layer/directory sync and remote scheduling traced; full cross-service proof open|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Native WAL unchanged by acceptor |
| Q2 | Byte LSN, no Raft entry index |
| Q3 | Term history separate from TLI |
| Q4 | Control metadata plus raw WAL and pageserver |
| Q5 | Record-aware durable end, byte transport |
| Q6 | Term-start quorum threshold |
| Q7 | No Raft rmgr required |
| Q8 | Durable acceptor term history; separate from a native PG shared-memory term map. |
| Q9 | Control history/horizons, retention lifecycle partial |
| Q10 | Common history validated |
| Q11 | Acceptor truncates bytes; compute repair separate |
| Q12 | No measured admission bound |
| Q13 | No cost comparison |
| Q14 | Acceptor has no heap; compute proof incomplete |
| Q15 | Selected-LSN compute bootstrap and durable safekeeper pull traced; all controller/remote failure variants unproved |
| Q16 | Native SyncRep feedback established |
| Q17 | SQL snapshot authority not established |
| Q18 | Batch → local layers → remote-index completion → projected/validated-visible LSN traced; this is not a full SQL-authority proof. |
| Q19 | Standby conflict/read-lock analysis incomplete |
| Q20 | Term-history selection and current-term threshold |

## Validation and incomplete coverage

No Rust safekeeper/walproposer build, PostgreSQL compute cluster or power-loss test was run. Runtime validation needs the pinned Rust workspace plus the corresponding patched PG dependency; the selected PG16 files were fetched earlier, not a fully initialized build. Rust/Cargo were absent from PATH and no isolated toolchain was installed. Source normal/error/restart traces do not replace pageserver/compute publication and membership fault campaigns.

[Brief dossier and previously checked sources](README.md).

Native PG comparison: the [PG17.6 SyncRep experiment](../experiments/native-syncrep-boundaries.md) distinguishes ProcArray wait, standby replay, cancellation and restart. This is a separate coordinator experiment on stock PG, not a test of this integration or its PG revision.

## Acceptor bootstrap closes the startup-sync assumption

The startup sync assumption was followed to start_safekeeper: unless no_sync it opens workdir and calls utils::crashsafe::syncfs before binding the WAL service. Pull bootstrap streams the donor snapshot archive into a temporary timeline, accepts regular files only, syncs each file, syncs the temporary directory, validates control-file version/generation and recovered WAL end, then calls load_temp_timeline. The global map installs CreationInProgress and checks generation tombstones to prevent concurrent resurrection. install_temp_timeline refuses to overwrite an existing corrupt/unloaded directory, syncs tenant/workdir, durable-renames temp to final, then loads and bootstraps the timeline. Failure removes the volatile creation marker and returns error; CreationInProgress is not reported as success. This establishes a concrete acceptor data+metadata installation sequence, distinct from compute PGDATA bootstrap. Donor retention hold is now traced with a specific early-cleanup boundary; the full post-install membership protocol remains open.

[safekeeper/src/bin/safekeeper.rs:482–500](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500), [safekeeper/src/pull_timeline.rs:650–683](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L650-L683), [safekeeper/src/pull_timeline.rs:710–786](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786), [safekeeper/src/timelines_global_map.rs:339–468](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468), [safekeeper/src/timelines_global_map.rs:723–751](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751).

<a id="static-2026-12-22"></a>

## Static deepening, 2026-12-22

Expanded the earlier pageserver boundary: batch→last_record, durable layer/directory→disk-consistent and separate remote-index scheduling were traced. Donor WAL-removal hold and selected-LSN compute bootstrap were checked. These close specific tracing gaps, not the full SQL-authority/remote-failure proof. [Details](commit-barrier-analysis.md), [batch][ps-batch], [layers][ps-flush], [donor][hold], [compute][compute].

[Six-question brief](analysis-brief.md) · [Components](project-overview.md) · [Diagrams](architecture-overview.md) · [Commit/recovery chains](commit-barrier-analysis.md) · [Source register](source-verification.md) · [UX](user-experience.md) · [Administration](admin-experience.md) · [PGiraffe takeaways](design-takeaways.md).


## Independent recheck result

Clarified cancellation: a WARNING may end waiting without quorum while retaining local COMMIT. Traced election donor selection → term history → basebackup-LSN guard and all-online-safekeeper waiting on the main bootstrap-sync path, with the early exits described below. Normal/recovery serving was traced through the term guard on WAL reads. Retention hold has a specific cleanup gap before SnapshotContext construction. [Details](commit-barrier-analysis.md), [guard][basebackup-guard], [cancel][syncrep-exit], [hold][hold-create].

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362


**Remote publication has two further frontiers.** Here generation is the tenant-shard attachment generation in the storage controller, not safekeeper membership generation. The upload queue prevents an index from bypassing upload/delete of a layer referenced by the proposed or active index; index uploads are serialized. The worker retries failed uploads and, after successful index upload, updates the clean index/projected remote LSN under the queue mutex. With generation-aware operation and LSN-update processing enabled, this is not yet the visible LSN: DeletionQueue validates generation through the controller, which checks both memory and the persisted database record. Only a positive result updates the visible slot; stale/missing generations are not published. Safekeeper feedback uses the visible LSN. Legacy `generation=None` publishes directly; disabling update processing does not advance this visible frontier through this path. This protects the remote-retention frontier rather than fencing SQL compute. [Queue dependencies][remote-deps], [ordering][remote-order], [upload][remote-upload], [retry][remote-retry], [publication][remote-publish], [validation][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback].

**Bootstrap sync has early exits.** Waiting for persisted commit from every apparently online safekeeper describes `HandleSafekeeperResponse` when sync reaches that loop. `ProcessPropStartPos` completes sync for empty history; `HandleElectedProposer` completes it when `truncateLsn == propTermStartLsn` without a new all-online round. Compute can also take a status-check fast path before starting sync: quorum responses must report identical `commit_lsn == flush_lsn`. That status check reads no term/generation from the response and does not by itself prove a joint-configuration transition. [Zero history][sync-fast-zero], [horizon][sync-fast-horizon], [compute check][bootstrap-status], [predicate][bootstrap-status-check].

[sync-fast-zero]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1340-L1360

[sync-fast-horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1270

[bootstrap-status]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1413-L1486

[bootstrap-status-check]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/sync_sk.rs#L54-L98

[remote-deps]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/upload_queue.rs#L204-L234

[remote-order]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/upload_queue.rs#L513-L558

[remote-upload]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2235-L2252

[remote-retry]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2303-L2344

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185

[remote-controller]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service.rs#L2535-L2603

[remote-feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L542-L559

[remote-generation-sql]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/persistence.rs#L840-L869
