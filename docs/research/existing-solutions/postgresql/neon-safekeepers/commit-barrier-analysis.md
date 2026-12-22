# Neon Safekeepers: Consensus barrier, PostgreSQL and recovery

English | [Русский](commit-barrier-analysis.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

<a id="mechanism"></a>
## 1. Authorizing further progress

**Safekeepers certify durable WAL; PG waits for quorum through SyncRep feedback.** SQL already executes on compute. Pageserver receives a separately capped stream and applies it to its versioned FSM; this is not ordinary PG-standby redo. [Quorum][quorum], [feedback][feedback], [sender cap][send].

```text
PG SQL → WAL → walproposer → safekeeper write/record/flush
 → quorum LSN (current term-start qualified)
 → PG ProcessStandbyReply → native SyncRep wake → SQL COMMIT reply
  (successful quorum branch; cancel/settings bypasses are discussed below)

committed WAL → pageserver ingest → last_record_lsn
 → durable layer files/directory → disk_consistent_lsn → scheduled remote uploads/index
```

## 2. Log states

| Position | Owner and meaning | Does not establish |
| --- | --- | --- |
| write / write_record / flush LSN | Local safekeeper storage | Quorum or SQL apply |
| Quorum commit LSN | Walproposer, term-start qualified | Pageserver layers already durable |
| Safekeeper commit LSN | min(received certificate, local flush) | Synchronous control persistence of every certificate |
| last_record_lsn | Ingested pageserver history | Already durable on disk |
| disk_consistent_lsn | Local durable layers | Completed remote upload/index |
| projected / visible remote LSN | Uploaded index / generation-validated feedback | Neither one event nor SQL authority |
| Safekeeper membership generation | Voter configuration / joint sets | Not pageserver attachment generation |
| Pageserver attachment generation | Storage controller / remote retention validation | Does not elect the SQL proposer or safekeeper voters |

Term, generation, tenant/timeline and PG timeline are separate fields. A message need not equal a WAL record; transport chunks, record-aware flush and certificate differ. [Storage startup][wal-open], [append][append], [pageserver batch][ps-batch], [layer flush][ps-flush].

## 3. Vote, append, commit and errors

Vote flushes received WAL and persists a higher term before reply. Elected selects common history and refuses truncation below committed LSN; physical truncate marks pending, syncs the file and only then permits append. Failure does not declare the suffix ready to write; boot requires reconciliation again. [Vote][vote], [elected][elected], [truncate][truncate].

Control persistence uses partial file and synced durable rename, except in `no_sync`. Startup syncfs before WAL service supplies another end-of-WAL recovery assumption. ACK without required flush and batched no-flush messages are not stable-storage vote/ACK. [Control][control], [rename/sync syscalls][control-syscalls], [startup][startup], [append][append].

Walproposer ignores flush below `propTermStartLsn`; joint generation computes each set's quorum and takes the minimum. This resembles current-term certification without implying every Raft rule. Commit certificates can persist less frequently than WAL; a recovered accepted suffix is not necessarily all committed. [Quorum][quorum], [append][append].

## 4. PG COMMIT and settings

Pinned PG16 ordinary path: COMMIT WAL → XLogFlush → TransactionIdCommitTree → SyncRepWaitForLSN → ProcArray exit. Walproposer feedback maps quorum to write/flush and pageserver disk-consistent feedback to apply. This is not a quorum gate inside local XLogFlush. [PG commit][pg-commit], [ProcArray][pg-procarray], [feedback][feedback].

`local/off`, unsuitable standby configuration and native cancel/terminate change waiting. Promotion tools set `synchronous_standby_names=walproposer`, without prohibiting all session overrides. Thus “every SQL COMMIT always implies quorum” is not established. `remote_apply` refers to pageserver durability, not another SQL PostgreSQL's redo. [Settings][pg-settings], [cancel][pg-cancel], [promotion config][promote].

Local native state can change before quorum. Neon SMGR stores permanent data differently from ordinary local PGDATA; temporary/unlogged relations use md.c. Heap-free safekeepers do not imply absence of every speculative compute effect or certify all custom AM/2PC paths. The complete native 2PC/DDL/SLRU/bulk matrix and external-tablespace contract are not certified here. [Storage split][smgr], [PG commit][pg-commit].

**Cancellation is not abort.** In this PG16 fork, QueryCancelPending ends SyncRep waiting with a WARNING, does not roll back the locally committed transaction and does not disable normal result output. Cleanup may be followed by ordinary CommandComplete, which cannot unconditionally mean a quorum certificate after such cancellation. ProcDiePending differs: it ends waiting and sets DestNone. Driver/network outcomes were not exercised. [Wait exits][syncrep-exit], [COMMIT caller][pg-commit], [completion path][commit-completion].

## 5. Pageserver apply, publication and page reads

WAL connection requests ordinary START_REPLICATION; sender distinguishes Commit and Flush watchers. Recovery streaming up to flush supports history repair rather than ordinary materialization. A received commit-LSN status alone does not publish page state. [Receiver][ps-connect], [watchers][send], [mode selection][stream-mode], [term guard during read][stream-term], [ingest][ps-ingest].

`DatadirModification::commit` writes batches/deletions under the writer lock, then `finish_write` advances last_record_lsn. This orders prefix publication in its page FSM; it is neither SQL COMMIT nor a proof that the entire cross-component path is atomic. Frozen-layer flush creates a file, syncs inode/directory, updates the layer map, advances local disk-consistent LSN and schedules layer/index upload. Remote completion is another stage: scheduling is not completed object-store publication. [Batch][ps-batch], [ingest publication][ps-publish], [file/directory sync][ps-layer], [flush/upload order][ps-flush].

Page service uses `request_lsn` and `not_modified_since`; waiting can depend on the necessary-change boundary rather than receiving every WAL byte through the requested LSN. This validates page versions, not a ReadIndex before each SQL SELECT. SQL snapshot/authority and superseded compute need separate contracts. [Page request][ps-page], [compute-side interval][page-lsn].


**Remote publication has two further frontiers.** Here generation is the tenant-shard attachment generation in the storage controller, not safekeeper membership generation. The upload queue prevents an index from bypassing upload/delete of a layer referenced by the proposed or active index; index uploads are serialized. The worker retries failed uploads and, after successful index upload, updates the clean index/projected remote LSN under the queue mutex. With generation-aware operation and LSN-update processing enabled, this is not yet the visible LSN: DeletionQueue validates generation through the controller, which checks both memory and the persisted database record. Only a positive result updates the visible slot; stale/missing generations are not published. Safekeeper feedback uses the visible LSN. Legacy `generation=None` publishes directly; disabling update processing does not advance this visible frontier through this path. This protects the remote-retention frontier rather than fencing SQL compute. [Queue dependencies][remote-deps], [ordering][remote-order], [upload][remote-upload], [retry][remote-retry], [publication][remote-publish], [validation][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback].


## 6. Bootstrap, retention and membership

Primary compute synchronizes safekeepers, obtains a selected LSN and requests pageserver basebackup. Replica must not run the same primary synchronization because it can displace an active proposer. A fresh local PGDATA is created; this is not in-place undo of old compute. [Prepare][compute], [sync subprocess][sync-sk], [basebackup][basebackup].

Safekeeper pull separately installs through temp-validate-sync-publish. Under the shared lock, donor selects a range and sets `wal_removal_on_hold` before streaming, preventing GC of required segments; its context releases hold on completion. Ordinary horizon is capped by persisted remote/backup/commit and local flush. These traces strengthen retention evidence without proving every controller race or remote-object failure. [Donor pin][hold], [pull][pull], [install][install], [durable publication][install-files], [horizon][horizon], [offload][backup].

Membership switch locally persists a higher generation; proposer quorum supports joint sets. Local switch/restore does not prove every administrative old→joint→new sequence. Greeting checks tenant/timeline/segment size, but a nonzero system-ID mismatch warns and updates rather than strictly rejecting every foreign sysid. [Generation][membership], [greeting][identity], [quorum][quorum].

## 7. Figure 8 analogue

Before current-term threshold, old history may remain accepted but not final. A new proposer selects a compatible prefix and cleans the uncommitted WAL suffix before append. Once a certificate establishes current-term start, eligible history selection must retain that prefix. This is conditional on quorum/identity/storage; literal Raft indexes/no-op are not assumed. [Election/history][elected], [quorum threshold][quorum]. A lost compute reply and cluster WAL commitment remain different events.

### Additional native PG16 paths

| Path | Source chain | Established implication |
| --- | --- | --- |
| PREPARE | Mandatory XLogFlush → MarkAsPrepared → SyncRep(false) | Local prepared state precedes separate quorum waiting |
| COMMIT PREPARED | Mandatory XLogFlush → CommitTree → SyncRep(true) | Local CLOG update is not another quorum certificate |
| ABORT PREPARED | Mandatory XLogFlush → abort status → SyncRep(false) | Separate outcome path, not physical undo by SQL rollback |
| SLRU | group_lsn checked when present; CommitTs uses 0 groups | Not every metadata write waits for quorum feedback |
| Permanent SMGR write | neon_wallog_page → local file cache; md.c for local/unlogged build and debug | Not arbitrary page upload to remote pageserver before WAL consensus |

[PREPARE][native-prepare], [finish][native-finish], [abort][native-abort], [SLRU][native-slru], [CommitTs init][native-commit-ts], [write branches][smgr-write]. Full prepared-state restoration, all AM and index-build transitions still need end-to-end proof. These are traced callers and limits, not executed tests.


## Clarification of the election/basebackup contract

`VotesCollected` selects a donor by last-log term, then flush LSN among the required voting sets. `ProcessPropStartPos` appends `(new term, donor flush LSN)` to term history. The ACK threshold is `flushLsn >= propTermStartLsn`, not a requirement to create and commit a separate native WAL no-op. Sync-safekeepers may use empty AppendRequest messages without new WAL records. [Vote/donor selection][vote-selection], [history/boundary][basebackup-guard], [empty recovery messages][empty-recovery], [quorum][quorum].

Before ordinary WAL generation, the basebackup start LSN, adjusted for WAL page headers, must match the selected boundary. A mismatch causes PANIC expecting a fresh basebackup. Code exceptions cover sync-safekeepers, replica promotion and walproposer restart in its own previously elected term. This is a concrete refusal to continue an incompatible compute, not proof of every external-controller action. On its main feedback-completion path, sync-safekeepers waits for persisted commit feedback from all apparently online safekeepers rather than only a minimal quorum; early exits are described below. [Guard][basebackup-guard], [completion condition][sync-completion].

## Clarification of retention-hold lifetime

A resident snapshot uses one `wal_removal_on_hold` bool, not a counter; concurrent snapshots are refused. Once SnapshotContext exists, Drop schedules asynchronous release. A fallible/await `wal_residence_guard` lies between setting the bool and constructing the context; errors or interruption before construction are not covered by that Drop. Automatic release therefore applies to an existing context, not every early exit. This is a specific cleanup boundary, not established WAL loss. [Set/create][hold-create], [Drop][hold-lifetime], [guard errors][hold-guard-error], [GC guard][hold-removal].

## synchronous_commit conditions in this integration

| Mode | What ordinary WAL-writing COMMIT waits for |
| --- | --- |
| off | May choose asynchronous local commit; quorum is not required for completion |
| local | Local XLogFlush without SyncRep quorum waiting |
| remote_write / on | Synthetic write/flush feedback means safekeeper quorum durability in both modes |
| remote_apply | Additionally waits for apply feedback: pageserver disk-consistent LSN, not redo by another SQL PG |

The table assumes effective standby configuration, max_wal_senders and no cancellation of the wait. WAL transport remains the same; the waiting condition changes. [Native request/mode][sync-request], [mode assignment][sync-mode], [synthetic feedback][feedback].

**Resident snapshot consistency:** a donor may include accepted WAL up to flush, not only the committed prefix. Before `ar.finish()`, acceptor term and last-log term are checked for changes; an error prevents successful archive completion. Retention hold protects segment availability, whereas this term check protects transferred-history consistency. Offloaded snapshots use a separate path. [Stream completion][snapshot-complete], [term check][snapshot-term].


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[backup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_backup.rs#L404-L467
[basebackup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1311-L1375
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[control]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/remove_wal.rs#L1-L33
[identity]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1000-L1046
[install]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[native-abort]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L2428-L2451
[native-commit-ts]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/commit_ts.c#L517-L528
[native-finish]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L2350-L2376
[native-prepare]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L1190-L1249
[native-slru]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/slru.c#L854-L898
[page-lsn]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L590-L711
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[pg-procarray]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L2285-L2295
[pg-settings]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L171-L195
[promote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L87-L105
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-connect]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L251-L285
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[ps-ingest]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L312-L515
[ps-layer]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5390-L5435
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[ps-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L4873-L4890
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
[smgr-write]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1598-L1680
[startup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500
[sync-sk]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1507-L1545
[truncate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598
[vote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088
[wal-open]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224

[vote-selection]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1164-L1240

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[empty-recovery]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1295

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[stream-mode]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L510-L526

[stream-term]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L840-L857

[control-syscalls]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/libs/utils/src/crashsafe.rs#L148-L168

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[hold-guard-error]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timeline.rs#L931-L990

[hold-removal]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timeline_manager.rs#L554-L578

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362

[sync-request]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/include/replication/syncrep.h#L16-L25

[sync-mode]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L1127-L1143

[snapshot-complete]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L167-L217

[snapshot-term]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L415-L435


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

[shard-gap]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5087-L5115

[remote-generation-sql]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/persistence.rs#L840-L869
