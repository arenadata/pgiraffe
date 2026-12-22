# Neon Safekeepers: Project overview

English | [Русский](project-overview.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**Neon separates PostgreSQL compute from WAL consensus and page storage.** Walproposer sends physical WAL to safekeepers; their Paxos-derived protocol selects history and supplies a quorum LSN. Pageserver consumes the permitted stream and stores page versions; on the configured synchronous path native SyncRep connects SQL COMMIT to quorum feedback. This is not a one-to-one implementation of Raft Figure 2.

## Components and scope

Compute is modified PostgreSQL with preload `neon`, its storage manager and walproposer. Safekeepers hold raw WAL, term/history/generation and horizons. Pageserver ingests records, stores versioned page layers and serves LSN-addressed pages. Compute tools/control plane prepare PGDATA and endpoint lifecycle; proxy routes initial connection setup. Object storage and storage management are separate dependencies. [Compute bootstrap][compute], [storage adapter][smgr], [sender][send], [pages][ps-page], [proxy][proxy].

## Integration and versions

A fork, extension and external services: **class 3 for added interfaces**, with **modified core recovery** and separate class-4 responsibility; not a stock-PG extension. The fork exports SMGR interfaces and reads `neon.signal`. Term/vote/quorum remain in walproposer/safekeeper; core recovery/readiness changes do not mean a new consensus wait inside native XLogFlush. [SMGR API][fork-smgr], [core recovery][fork-recovery].

Main pin: `fa504217c61bbcaf5c512d75830564541f917f8f`. PG16 gitlink: `a42351fcd41ea01edede1daed65f651e838988fc`, used for native transaction traces. The pin also lists PG14/15/17 submodules; equivalence of every conclusion across them is unproved here. Original gitlinks were not initialized; PG16 was read in a separate pinned copy. [Gitlinks][links].

## Consensus object

Consensus covers WAL bytes, term boundaries and safekeeper configuration, not SQL commands. No mandatory duplicate replicated payload ledger over the same bytes is required. Safekeeper flush, quorum commit, pageserver ingest, local-layer durability and remote consistency are separate coordinates. [ACK][append], [quorum][quorum], [pageserver publication][ps-batch].


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[fork-recovery]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xlog.c#L5086-L5145
[fork-smgr]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/include/storage/smgr.h#L101-L152
[links]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/.gitmodules#L1-L16
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
