# Neon Safekeepers: Architectural takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## 💡 A WAL voter need not execute SQL

A WAL voter has no heap, so suffix replacement is a log-storage operation. PGiraffe can separate payload acceptance from SQL execution; compute/pageserver repair obligations remain. Cost: a different storage architecture. [History][elected], [compute][compute].

## 💡 Explicit publication frontiers

Quorum → ingest → local disk → remote index are distinct dependencies. PGiraffe needs an owner, crash recovery and clear ACK meaning for each. `lastApplied` without naming its FSM is insufficient. [Quorum][quorum], [ingest][ps-batch], [disk/upload][ps-flush].

## 💡 Retain donor history through transfer

Snapshot sets WAL-removal hold under the same shared lock used to select the range; install separately validates and durably publishes state. This is lifetime pinning rather than timer-only retention. It must cover every error/cancel exit: the fallible acquisition before SnapshotContext construction is not covered by its Drop. [Hold][hold], [install][install-files].

## ⚠️ SyncRep feedback does not prohibit every speculative effect

Native commit remains separate; cancel/settings change waiting. Temporary/unlogged state is local. PGiraffe needs explicit SQL contracts and allowed overrides. [PG][pg-commit], [cancel][pg-cancel], [storage][smgr].

## ⚠️ Compute replacement requires storage/control infrastructure

Avoiding transfer of the old node's relation pages comes from separated storage, not one extension. UX benefits must be assessed against safekeeper/pageserver/remote-store and fork maintenance costs. [Compute][compute], [fork][fork-recovery].

## ❓ Do not import the whole protocol by Raft analogy

Generation/history and term-start resemble useful safeguards; complete administrative transitions, superseded-compute reads, remote failures and mixed versions remain separate obligations. [Register](source-verification.md).


## 💡 Check compute compatibility with the chosen WAL prefix

The basebackup-LSN guard prevents an ordinary walproposer from continuing an incompatible compute: a fresh copy is required. PGiraffe can reuse an explicit admission contract joining selected history to the physical copy; each exception needs its own justification. [Guard][basebackup-guard].

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[fork-recovery]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xlog.c#L5086-L5145
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435


**Addition:** remote-index upload completion and authority to advance a visible retention horizon are separated by generation validation. PGiraffe should distinguish stored data from authority to declare old history disposable. This is a storage-generation contract rather than a universal SQL-leader authority check. [Publication][remote-publish], [validation][remote-validate].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185
