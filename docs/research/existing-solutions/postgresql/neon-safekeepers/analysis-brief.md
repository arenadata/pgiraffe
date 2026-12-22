# Neon Safekeepers: six-question brief

English | [Русский](analysis-brief.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

**Neon separates PostgreSQL compute from WAL consensus and page storage.** Walproposer sends physical WAL to safekeepers; their Paxos-derived protocol selects history and supplies a quorum LSN. Pageserver consumes the permitted stream and stores page versions; on the configured synchronous path native SyncRep connects SQL COMMIT to quorum feedback. This is not a one-to-one implementation of Raft Figure 2.

## 1. How do log and WAL fit?

Safekeeper raw WAL/control metadata use LSN/term coordinates; quorum feedback holds PG SyncRep while pageserver has separate ingest/disk/projected-remote/validated-visible boundaries. [Quorum][quorum], [feedback][feedback], [layers][ps-flush].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 2. Client failover

Proxy/compute lifecycle select a backend; byte/session protocol provides no general SQL dedup. Compute replacement creates fresh PGDATA rather than moving an existing backend. [Proxy][proxy], [prepare][compute].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 3. Initial state

Safekeeper pull installs a WAL/control snapshot; compute separately obtains a pageserver basebackup at the selected LSN. Walproposer checks that the copy starts at the selected history boundary and refuses mismatches on the ordinary path. These are two bootstrap protocols. [Pull][pull], [compute][compute], [guard][basebackup-guard].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 4. Membership

Generation-based membership and joint quorum exist; local installation of a higher generation is not a proof of the complete admin lifecycle. [Switch][membership], [joint quorum][quorum].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 5. Who replicates

Walproposer→safekeepers carries data through a custom protocol; downstream uses PG replication framing. Native SyncRep supplies waiting, not an ordinary remote PG standby. [Sender][send], [feedback][feedback].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).

## 6. Log object

Physical WAL bytes/record boundaries, term history and configuration; safekeepers do not replay SQL commands. Pageserver apply creates versioned data/metadata rather than executing original SQL. [Append][append], [page batch][ps-batch].

Details: [architecture](architecture-analysis.md), [barriers](commit-barrier-analysis.md), [conditions and gaps](source-verification.md).


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435
