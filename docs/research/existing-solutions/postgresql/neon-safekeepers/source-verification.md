# Neon Safekeepers: static source verification

English | [Русский](source-verification.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

The six Analysis Questions and PGiraffe Q1–Q20 are separate lists. Q1–Q20 remain in architecture-analysis and are not requirements imposed on another product.

**Statuses:** C — established in code; A — conditional; N — absent in the inspected path; O — insufficient evidence. Status concerns the proposition, not the entire project.

| Question / chain | Established answer | Status | Conditions | Evidence | Missing link / boundary |
| --- | --- | --- | --- | --- | --- |
| S01. Vote / stable term | Flush accepted WAL, persist term, then reply; no_sync excluded. | C/A | no_sync=false; storage honors flush/rename | [Code][vote] | Full host-loss composition across control and WAL |
| S02. Suffix replacement | Validate history and committed floor; pending truncate must finish before append. | C/A | Term/history verified; committed floor retained | [Code][elected] | All restart interleavings beyond the traced pending retry |
| S03. Quorum / generation | Term-start qualification and both-set joint quorum exist; full controller sequence remains open. | C/A | Correct generation; both joint quorum sets | [Code][quorum] | Controller-authorized generation change sequence |
| S04. SQL publication | Native SyncRep waits after local transaction status; overrides/cancel matter. | C/O | Primary PG16; synchronous wait enabled and not canceled | [Code][pg-commit] | Complete concurrent role-loss/SQL-publication composition; other PG versions |
| S05. Pageserver ingest | Batch writes precede last_record publication; not local disk durability. | C/A | Ordinary committed stream; sequential record ingest | [Code][ps-batch] | Full SQL authority across ingestion/read service |
| S06. Layer durability | File/directory sync precedes local layer publication; remote scheduling is separate. | C/A | Successful file + directory sync | [Code][ps-layer] | Remote install/reload and full lifecycle composition; upload completion is covered by S16 |
| S07. Page reads | Page-version interval checks differ from SQL authority/snapshot proof. | C/O | Request interval valid; required LSN available | [Code][ps-page] | Global read authority; page freshness alone is insufficient |
| S08. Donor retention | Hold protects an existing context lifetime; an early guard error before context is not covered by its Drop. | C/A | WAL-removal hold acquired under shared timeline state | [Code][hold], [construction][hold-create], [Drop][hold-lifetime] | Remote/controller errors beyond the local hold lifetime |
| S09. Install / compute | Safekeeper durable install and compute basebackup are distinct; not universal in-place repair. | C/A | Correct tenant/timeline and selected LSN; valid backup | [Code][compute] | All control-plane replacement/fencing variants |
| S10. Identity validation | Greeting validates several IDs but warns/updates sysid mismatch; trust boundary must remain explicit. | C/O | Trusted proposer/configuration boundary | [Code][identity] | Cluster-wide proof for accepted sysid warning/update |
| S11. Client retry / session | Proxy connection/cancel paths do not supply SQL result dedup or live-session migration. | C/N | Inspected relay and cancellation paths | [Code][proxy] | No SQL dedup/live-session migration in this path |
| S12. Native special paths | Full 2PC/DDL/SLRU/bulk/tablespace and all-PG-version matrix remains unproved. | O | PG16 gitlink; permanent SMGR versus local fallbacks | [Code][smgr] | All native DDL/SLRU/bulk/tablespace/version combinations |
| S13. Cancellation outcome | Query cancel ends waiting with a WARNING; ordinary COMMIT completion remains possible. | C/A | PG16; QueryCancelPending in SyncRep; no new fatal error | [Wait][syncrep-exit], [completion][commit-completion] | Concrete drivers/networks untested; this is not quorum ACK |
| S14. Basebackup admission | Ordinary proposer checks the copy's start LSN against selected history and refuses mismatch. | C/A | Explicit sync/restart/promotion exceptions | [Guard][basebackup-guard] | Every controller action after PANIC not traced |
| S15. Bootstrap availability | Main sync-feedback path waits for all online nodes; empty-history/horizon and compute-status fast paths exist. | C/A | Sync-safekeepers reaches feedback completion loop | [Condition][sync-completion], [early exit][sync-fast-horizon], [zero history][sync-fast-zero], [compute][bootstrap-status] | Not a latency/RTO measurement or a rule for every SQL COMMIT |
| S16. Remote publication | Index completion gives projected LSN; generation validation permits visible feedback. | C/A | Pageserver attachment generation; process_remote_consistent_lsn_updates enabled; legacy separate | [Order][remote-order], [publish][remote-publish], [validate][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback] | Complete controller-generation lifecycle and compute fencing do not follow from this retention contract |

## Assumptions and proof chains

Only pinned versions and stated modes are covered. Identity/configuration must be correct, no-sync modes excluded from strict claims, and storage must honor write/sync/rename contracts. ACK, publication, failure and restart conditions belong to specific paths rather than method names. Full chains/settings: [commit-barrier-analysis](commit-barrier-analysis.md). Components: [project-overview](project-overview.md); processes/flows: [architecture-overview](architecture-overview.md).

## What this review strengthens

Expanded the earlier pageserver boundary: batch→last_record, durable layer/directory→disk-consistent and separate remote-index scheduling were traced. Donor WAL-removal hold and selected-LSN compute bootstrap were checked. These close specific tracing gaps, not the full SQL-authority/remote-failure proof. [Details](commit-barrier-analysis.md), [batch][ps-batch], [layers][ps-flush], [donor][hold], [compute][compute].

## Limits and retained evidence

A diagram or twenty Q rows does not close the table's open items. The named cross-store, concurrency, identity, publication or lifecycle proofs are still required. Source alone does not establish numeric latency/throughput/RTO. Existing tests/logs were neither changed nor rerun; Figure 8 is not marked executed. Missing runtime observation does not make an implemented mechanism absent.

## Pinned PG forks

The main tree pins four gitlinks: PG14 `2155cb165d05f617eb2c8ad7e43367189b627703`, PG15 `2aaab3bb4a13557aae05bb2ae0ef0a132d0c4f85`, PG16 `a42351fcd41ea01edede1daed65f651e838988fc`, PG17 `1e01fcea2a6b38180021aa83e0051d95286d9096`. A separate complete source copy and native traces were obtained for PG16; this comparison does not certify PG14/15/17. Gitlink refs were checked locally; no submodule update/build ran.

## Sources and protocol

Pinned source: [neondatabase/neon](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). Raft.pdf provides comparative obligations (§5–§8), not a reason to rename another protocol Raft. Source inventory is pinned in the shared [manifest](../source-manifest.json).
PG16 dependency was inspected from a separate complete source copy of the pinned gitlink; native traces are limited to the named functions. Earlier selected-file observations are extended; PG14/15/17 and Lakebase/Hadron variants are not equated to this trace.


## Independent audit: changes

Clarified cancel/COMMIT outcome, the term-start boundary without a mandatory native WAL no-op, and the basebackup-LSN admission guard. Hold release is scoped to an existing context, with the early cleanup gap explicit. The dossier supports comparison of WAL/storage/compute separation; full controller generation/fencing and SQL authority contracts remain unproved.

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[identity]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1000-L1046
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[ps-layer]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5390-L5435
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
[vote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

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
