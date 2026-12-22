# Neon Safekeepers: User experience

English | [Русский](user-experience.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

## Application path

An ordinary PG driver reaches an endpoint/proxy that prepares the compute connection and cancellation mapping. This promises no migration of a live backend on compute replacement. Initial connection retry differs from replaying SQL after a lost response. [Proxy session][proxy], [relay interface][proxy-module].

## Meaning of successful COMMIT

With effective `synchronous_commit`/standby settings, ordinary COMMIT waits for quorum feedback. `local/off` change the contract. Query cancellation may end SyncRep waiting with a WARNING and retain normal completion of local COMMIT without an established quorum; termination separately suppresses further output. Concrete driver outcomes were not exercised. [Exit branches][syncrep-exit], [completion][commit-completion]. Pageserver apply feedback concerns its own disk consistency, not every SQL reader. [PG path][pg-commit], [feedback][feedback], [cancel][pg-cancel].

## Reads and session state

A local PG snapshot differs from a pageserver page-version request. WAL quorum does not prove per-request authority for arbitrary old compute. This chain contains no universal SQL request-ID/result store; connection errors do not establish rollback and blind retries can duplicate work. External control-plane fencing and complete SQL-read contracts need additional evidence. [Page service][ps-page], [proxy][proxy].

Session SET/temp objects/locks/cursors/prepared statements do not move to a new PG session through WAL protocol. Temporary/unlogged relations remain local, outside the persistent page-layer transfer guarantee. No driver/runtime failover scenarios ran here. [Storage][smgr], [compute replacement][compute].

## PGiraffe assessment

Useful patterns: ordinary PG endpoints hiding storage consensus, and reproducible compute creation from selected history. Cost: complete control plane, network page access, object store and the endpoint/fencing lifecycle not fully established here. Few SaaS-user actions do not imply few self-hosted operational components.


[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[proxy-module]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L20-L35
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362
