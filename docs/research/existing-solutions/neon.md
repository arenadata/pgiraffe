# Neon: WAL consensus with safekeepers

## Overview

Neon separates the process that generates WAL from the voters that store it.
The design helps answer two [design questions](../../open-questions.md):
Which WAL history should a replacement writer continue? Which position on that history has a durable quorum?

```text
PostgreSQL compute (WAL proposer)
   | WAL bytes and term history                 ^ durable record positions
   v                                            |
Safekeepers A, B, C ----------------------------+
   | committed WAL only
   v
Page server
```

Neon calls the algorithm [Paxos-based](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/docs/walservice.md#L30-L33). Its [executable specification describes a Raft-like protocol](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/spec/ProposerAcceptorStatic.tla#L3-L12). Compute proposes physical WAL. Separate safekeepers vote and store it. The [write path](#1-wal-and-durability) converts quorum flush into [synchronous replication feedback](#2-sql-and-page-server-progress). The page server consumes the committed prefix.

[Election](#3-election-and-fencing) selects a WAL history, not a database host. [Membership changes](#4-membership) require a controller and two majorities during the transition. [Bootstrap](#5-recovery-and-bootstrap) obtains a base backup at a safe position. The [failure example](#6-failure-example-and-reuse) shows why the latest WAL byte alone cannot identify the correct history.

**Deployment verdict:** The [compute build](#8-extension-or-core) combines a preloaded C extension with a modified PostgreSQL server.
Separate services hold the votes and pages. This design does not demonstrate consensus on three stock PostgreSQL servers.
See the [proposed upstream tests](#7-what-changes-with-local-postgresql-data-files) and [open questions](#open-questions).

**Sources:** Neon repository links use revision `fa504217c61bbcaf5c512d75830564541f917f8f`. The [protocol description](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/docs/safekeeper-protocol.md#L1-L16) identifies the SQL acknowledgement contract. The [static model](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/spec/ProposerAcceptorStatic.tla#L14-L18) assumes instant delivery and immediate WAL copying. The implementation links above establish the runtime checks.

## 1. WAL and durability

PostgreSQL generates WAL, including the transaction commit record. A [background worker acts as a physical WAL sender](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L5-L13). It reads the [local flush position](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L1587-L1591) and [broadcasts the available range](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L1661-L1670). An [append header](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1587-L1598) carries generation, term, start and end LSNs, commit LSN and truncation LSN. The worker [reads the WAL bytes for that range](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1712-L1725). Empty requests serve as heartbeats.

After [term checks](#3-election-and-fencing), a safekeeper [rejects gaps and overwrites and writes the bytes](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1324-L1356). The receiver [batches flushes until a timer expires or the queue empties](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/receive_wal.rs#L594-L626). Storage [decodes complete records](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L479-L490), [synchronizes the file](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L495-L521) and reports the [last flushed record boundary](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L410-L416). This durability claim requires [disk synchronization enabled](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L253-L267).

The proposer [counts missing replies and positions below the term start as zero](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1954-L1976). It sorts the positions and selects the highest LSN that a majority has flushed. For three voters this is the middle value. [Selection code](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1978-L1985):

```c
	return responses[mset->len - MsetQuorum(mset)];
```

**Sources:** Neon implementation links in this section.

## 2. SQL and page server progress

The [local control plane configures `walproposer` as a synchronous standby](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L512-L516). When quorum progress increases, the proposer [broadcasts the new commit LSN, then processes PostgreSQL feedback](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2100-L2114). It uses the [minimum page server `disk_consistent_lsn` for apply](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2153-L2165). [`ProcessStandbyReply` reports quorum commit as both write and flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2175-L2201) and wakes synchronous waiters. Thus the [documented synchronous commit response](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/docs/safekeeper-protocol.md#L5-L9) requires the commit record on a quorum. It does not imply page server application or establish when other SQL transactions see the result.

Each safekeeper [takes the commit LSN from an append](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1363-L1367) or [a peer with the same last log term](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1406-L1415). It [advances monotonically, caps progress at local flush and persists the term crossing](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1266-L1286). The [page server stream stops at this commit position](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L512-L523). The [receiver ingests interpreted records into a modification](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L434-L452). Only the separate term-qualified recovery mode can stream through local flush beyond commit.

**Sources:** Neon implementation links in this section.

## 3. Election and fencing

The proposer [collects the maximum greeting term](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L991-L1004) and [increments it after quorum](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L881-L913). A safekeeper [checks generation, flushes pending WAL and persists a strictly higher term before granting a vote](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1056-L1088). The promised term fences writers. The [history through the local flush LSN](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L917-L928) identifies the durable log. A vote alone does not move that boundary.

Among votes, the proposer [selects the highest last log term, then the greatest flush LSN](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1133-L1148). It [copies the donor history and appends the new term at the donor's flush LSN](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1378-L1384). A caught-up voter can therefore [adopt the new term without a new WAL record](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/spec/ProposerAcceptorStatic.tla#L7-L11). Equality with the term start passes the [quorum test](#1-wal-and-durability).

For each voter, the proposer [finds the last common term and takes the earlier end of that term](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1471-L1513). Without a common term it starts at the first history entry. The voter [recomputes the point, rejects disagreement and asserts that commit is preserved](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1139-L1178). It then [truncates WAL](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1199-L1204) and [persists the selected history](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1245-L1247).

An append with the [wrong generation or term cannot write WAL](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1298-L1322). A stale writer receives the higher term. The [proposer exits with `FATAL`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1819-L1835), rather than immediately terminating PostgreSQL.

**Sources:** Neon implementation links in this section.

## 4. Membership

The proposer parses an [optional `g#N:` prefix](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L109-L133). A positive generation [requires wire version 3](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L183-L187) and [disables implicit timeline creation](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L660-L666). Version 3 alone does not activate joint voting. With generations disabled and no learned configuration, the [legacy path uses one list](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1999-L2026). A [higher configuration in a greeting forces a restart once campaigning begins](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L940-L977). Uninterrupted writes are not established.

In a joint configuration, both [greetings](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L893-L913) and [votes](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1219-L1230) require a majority in each set. Commit uses the [lower of the two majority positions](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2028-L2035).

The storage controller [notifies compute and installs the joint configuration on an old majority](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1272-L1298). It [sorts successful `(last_log_term, flush_lsn)` pairs and selects index `quorum_size - 1`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1602-L1625). For three members this selects the second of three successes, or the higher of two. It [copies missing timelines](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1312-L1330), then [requires a new majority at that position or later](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1342-L1355) using a [pair comparison](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L928-L940). It [increments the generation and removes the joint set](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1363-L1372). The [controller database update makes migration irreversible before final notifications](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service/safekeeper_service.rs#L1390-L1421).

**Sources:** Neon implementation links in this section.

## 5. Recovery and bootstrap

On restart, a safekeeper [scans for the WAL end from the stored commit position when nonzero](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L166-L205). A replacement primary needs a position before it can request non-relation files from the page server. [Choosing the position alone is insufficient](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L13-L27): the page server needs a source that can stream through it.

The [primary startup path](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1626-L1650) first [queries a majority](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1443-L1483). It accepts a shortcut only if [all replies know the timeline and all commit and flush positions are identical](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/sync_sk.rs#L53-L97). Otherwise it runs [`postgres --sync-safekeepers`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1507-L1512).

After [election](#3-election-and-fencing), standalone sync can exit early for a [zero start](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1352-L1363) or [a truncation position equal to the term start](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1260-L1271). Otherwise it [waits for quorum progress and for every non-offline voter to report commit through the term start](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2145-L2172). The [reply distinguishes flush from persisted commit](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1091-L1098). This explains the [forced control file flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1280-L1286).

Compute [requests the base backup at the selected LSN](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1336-L1362). The ordinary proposer [compares the page-header-adjusted term start with the redo start](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1392-L1432). A mismatch triggers `PANIC` for a fresh backup unless the donor's last term was this compute's own. Replica promotion bypasses this check. This path does not demonstrate `pg_rewind` repair of a former primary.

**Sources:** Neon implementation links in this section.

## 6. Failure example and reuse

Illustration, not a test result. Assume three voters A, B and C. In term 7, A and B flush through record boundary 100. The client receives success. Only A flushes through 120 before isolation. [Quorum selection](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1954-L1985) cannot confirm 120.

B and C elect a term 8 proposer. B has 100 and C has 90, both in term 7. [Donor selection](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1139-L1147) selects B. C must reach 100 before its reply counts. B and C can then commit a different suffix through 110. On reconnection, A's term 7 ends at 120 locally but at 100 in the new history. The [common-point rule](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1488-L1504) selects 100. A [discards the unconfirmed suffix](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1199-L1204). The acknowledged prefix survives even though A had the largest numeric LSN.

Reusable decisions: store [term boundaries separately from WAL records](#3-election-and-fencing), count [complete durable records only](#1-wal-and-durability), separate [quorum commit from page application](#2-sql-and-page-server-progress), and test [both membership majorities](#4-membership). Model a crash after quorum flush but before [commit propagation](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2100-L2114). Require [bootstrap](#5-recovery-and-bootstrap) to recover the acknowledged prefix even if the stored commit position lags.

## 7. What changes with local PostgreSQL data files

**Separate a durable byte position from a replayable record boundary.** PostgreSQL 18.0 [can send part of a WAL record before a timeline switch](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3232-L3240).
The receiver [publishes the flushed position, wakes recovery and sends feedback](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L989-L1027).
Test a disconnect halfway through a record. Require a replacement writer to identify a valid record boundary on the selected history.
Treat a flush report as evidence of storage, not permission to serve a snapshot.

**Keep evidence of the losing branch.** A PostgreSQL data directory can contain pages from WAL that the winning history excludes.
PostgreSQL 18.0 [skips rewind for equal timeline IDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L367-L378).
For different timelines it [locates the fork](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L385-L398) and [scans the target WAL for modified pages](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L481-L489).
If a former primary wrote divergent pages, deleting its old WAL first can remove the evidence needed for repair.

**Design proposal:** Retain both timeline histories and enough WAL for repair before replacing any divergent bytes.
If terms can diverge under one timeline ID, either represent the fork in PostgreSQL history or extend the rewind tool.
Until that choice is verified, keep the node offline and rebuild from a trusted base backup when necessary.
Compare this cost with [preventing divergent page writes](polardb.md#8-what-to-test-in-upstream-postgresql).

**Sources:** PostgreSQL 18.0 streaming and rewind paths linked above; [recovery requirements](../../architecture/replication-reliability.md#8-can-wal-serve-as-the-raft-log).

## 8. Extension or core?

The [build installs PostgreSQL before it builds the extensions](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/Makefile#L124-L133).
For PostgreSQL 17, [the submodule declaration](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/.gitmodules#L13-L16) names the Neon branch.
The [submodule entry at the studied Neon revision](https://api.github.com/repos/neondatabase/neon/contents/vendor/postgres-v17?ref=fa504217c61bbcaf5c512d75830564541f917f8f) fixes the server revision at `1e01fcea2a6b38180021aa83e0051d95286d9096`.
The checks below concern that build. They do not identify the version of a hosted instance.

| Component | Verified deployment | What pgiraffe would need |
|---|---|---|
| Proposer | The [local configuration preloads `neon`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L488-L489). Its [initialization](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/neon.c#L511-L521) starts proposer setup. The [registered worker starts after recovery](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L689-L705). | [Worker registration](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/postmaster/bgworker.h#L114-L118) is a stock feature. An extension can run the protocol and calculate quorum positions. This worker starts too late to control initial replay. |
| Feedback | [Synchronous replication](#2-sql-and-page-server-progress) is a stock feature. The direct call from the extension requires the server change below. | A prototype can use ordinary standby messages. Enforce the quorum decision in core before SQL visibility and success. |
| Startup | The [modified server dispatches `--sync-safekeepers`](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/main/main.c#L233-L238). The [extension runs the standalone election](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L159-L175). | The command itself is optional. Enforce safe replay and admission for every [recovery path](../../architecture/extension-feasibility.md#5-replay-promotion-and-rejoin), including restart with local WAL. |
| Voters and membership | External [safekeepers](#1-wal-and-durability) store WAL. The [storage controller](#4-membership) coordinates changes. | Place voter state on each PostgreSQL node. An extension can count both majorities. Persist the active configuration and apply it to elections, commits and fresh reads. Test write availability during replacement. |
| Storage and replacement | The external [page server](#2-sql-and-page-server-progress) consumes committed WAL. [Compute startup](#5-recovery-and-bootstrap) obtains a backup. | A local replica needs a safe replay limit, a promotion check and [repair of divergent files](#7-what-changes-with-local-postgresql-data-files). A vote does not repair pages. |
| Fresh reads and automatic failover | The [higher-term check](#3-election-and-fencing) fences appends. The checked paths do not establish a fresh SQL read fence or automatic replacement of an isolated compute. | Confirm authority for each new read or waiting batch. Enforce application before [snapshot selection](../../architecture/extension-feasibility.md#4-transaction-and-read-boundaries). Preserve fixed snapshots. Restrict stale reads to protected committed data. |

**Direct feedback depends on the fork.** The [fork header](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/include/replication/walsender.h#L60-L66) explicitly exposes `ProcessStandbyReply` for the proposer.
The [server splits message parsing from feedback processing](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/replication/walsender.c#L2417-L2435).
The [extension calls the second function](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2181-L2201).
The [server updates sender positions and releases waiters](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/replication/walsender.c#L2493-L2510).
In [upstream 17.0](https://github.com/postgres/postgres/blob/d7ec59a63d745ba74fba0e280bbf85dc6d1caa3e/src/backend/replication/walsender.c#L2386-L2409) and [18.0](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L2402-L2425), the static handler reads the wire message itself.
That path [releases synchronous waiters](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L2491-L2492). It does not expose the same direct call.

**What the fork proves about visibility.** On the ordinary WAL-logged commit path, [the transaction remains active and holds locks during the wait](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/access/transam/xact.c#L1532-L1536).
The [backend leaves the active array later](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/access/transam/xact.c#L2335-L2339).
But [the wait can return immediately](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/replication/syncrep.c#L178-L187).
The [cancellation branch](https://github.com/neondatabase/postgres/blob/1e01fcea2a6b38180021aa83e0051d95286d9096/src/backend/replication/syncrep.c#L317-L325) warns about local commit and leaves the wait.
Thus return from this function alone cannot certify quorum commitment. These branches do not establish which settings or cancellations a hosted client can use.

**Comparison and proposed test.** [BiHA vendor documentation](biha.md#2-extension-and-core) identifies an extension and server patches.
[PolarDB source](polardb.md#3-sql-visibility-and-page-writes) shows checks on the synchronous publication and page-write paths.
Neon instead places durable voting outside compute. For the [three-node target](../../architecture/replication-reliability.md#7-agreed-research-scope), isolate the writer from both peers.
Keep its client connected. Cancel a waiting commit and take a new snapshot from another session.
Require no unconfirmed success or visibility, even before a higher term reaches the writer.
Let the pair recover automatically. Verify prior acknowledged writes and reject fresh reads on the isolated node.
Repeat with all nodes isolated. No node may commit new writes.
Measure failover time separately from safety. Compare throughput, latency, WAL volume, recovery time and resource use with synchronous replication.
Test backups, point-in-time recovery, client protocols and operation with consensus disabled. The [failure example](#6-failure-example-and-reuse) does not verify these properties.

**Sources:** Pinned compute, extension, server and upstream paths above; [extension feasibility](../../architecture/extension-feasibility.md); [research scope](../../architecture/replication-reliability.md#7-agreed-research-scope).

## Open questions

- Can another SQL session see a change while the writer waits for a quorum? Test a second snapshot, cancellation and asynchronous commit separately. Neon documents a [client response rule](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/docs/safekeeper-protocol.md#L5-L9). The [feedback function](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2175-L2201) does not establish a snapshot rule.
- Who prevents reads on an isolated compute and starts its replacement? A [higher-term reply restarts the proposer](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1819-L1835). A partition can prevent that reply. The [startup check](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1392-L1432) does not establish automatic failover or a read fence.
- What protects the bootstrap shortcut during migration? It counts a [majority of listed endpoints](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1443-L1483). The proposer checks [two sets separately](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1219-L1230). Verify the caller's guarantees before reusing the shortcut.
