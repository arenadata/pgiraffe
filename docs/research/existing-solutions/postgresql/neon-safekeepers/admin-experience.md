# Neon Safekeepers: Deployment and administration

English | [Русский](admin-experience.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## Components and configuration

Requires matching PostgreSQL fork/extension, compute tools, safekeeper service, pageserver, endpoint/proxy/control-plane services and storage/remote-upload infrastructure. Broker/storage-controller roles depend on mode; the source tree is not evidence of one universal installation command. PG14–17 gitlinks are separate; native proof here uses PG16. [Dependencies][links], [compute][compute], [page layers][ps-flush].

Configure tenant/timeline IDs, endpoint spec, safekeeper addresses/generation, pageserver/storage credentials and sync policy. Exclude `no_sync` from strict durability claims; synchronous settings must be effective, not merely present in the initial spec. [Control][control], [generation][membership], [promotion settings][promote].

## Bootstrap and repair

Safekeeper install: donor snapshot hold → temp files → validate → sync → durable directory publication → load. Compute: selected safekeeper LSN → pageserver basebackup → fresh PGDATA. The second procedure is not replaced by truncating the WAL of previously running compute. [Donor][hold], [pull][pull], [install][install-files], [compute][compute].

## Observability, retention and maintenance

Observe local WAL write/flush, commit certificate, pageserver last_record/disk/remote, upload horizon, generation and pending truncate separately. WAL GC uses the minimum persisted horizons; offload advances backup_lsn after upload. Page/remote-store lag differs from missing quorum. [Horizon][horizon], [offload][backup], [layers][ps-flush].

Control/WAL format compatibility, every mode switch, removal of the last usable donor and major PG upgrade have no universal safe procedure inferred from membership endpoints. Operational latency/RTO and service independence were not measured. These are source contracts, not a tested standalone production installation.


## Bootstrap and cleanup conditions

Walproposer checks basebackup LSN against selected history, with explicit exceptions. Sync-safekeepers may wait for every online node, unlike minimal-quorum COMMIT. Resident snapshot hold is released asynchronously by an existing context's Drop; early guard-acquisition errors before context construction have a separate cleanup boundary. Not every failed snapshot is automatically released. [Guard][basebackup-guard], [sync][sync-completion], [hold creation][hold-create], [Drop][hold-lifetime].

[backup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_backup.rs#L404-L467
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[control]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/remove_wal.rs#L1-L33
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[links]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/.gitmodules#L1-L16
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[promote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L87-L105
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413


Diagnostics must distinguish uploaded/projected remote LSN from validated-visible LSN: controller-validation delay can hold feedback and WAL retention after successful index upload. This is not a missing WAL quorum. [Publication][remote-publish], [validation][remote-validate], [feedback][remote-feedback].

**Bootstrap sync has early exits.** Waiting for persisted commit from every apparently online safekeeper describes `HandleSafekeeperResponse` when sync reaches that loop. `ProcessPropStartPos` completes sync for empty history; `HandleElectedProposer` completes it when `truncateLsn == propTermStartLsn` without a new all-online round. Compute can also take a status-check fast path before starting sync: quorum responses must report identical `commit_lsn == flush_lsn`. That status check reads no term/generation from the response and does not by itself prove a joint-configuration transition. [Zero history][sync-fast-zero], [horizon][sync-fast-horizon], [compute check][bootstrap-status], [predicate][bootstrap-status-check].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185

[remote-feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L542-L559

[sync-fast-zero]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1340-L1360

[sync-fast-horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1270

[bootstrap-status]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1413-L1486

[bootstrap-status-check]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/sync_sk.rs#L54-L98
