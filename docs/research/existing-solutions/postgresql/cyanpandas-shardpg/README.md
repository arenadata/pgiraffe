# CyanPandas/ShardPG

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3`](https://github.com/CyanPandas/ShardPG/tree/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/CyanPandas--ShardPG`. No upstream files changed.

## Earlier PartWAL experiment, not the current ShardPG consensus source
The pinned tree has `pg-partdist-src`, packaged PG binaries and gitlinks to Citus (`ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`) and PostgreSQL (`e9067809ee722ed18152baed2191eaf92d770b29`). No `pg-raft-src` tree or active Raft protocol was found. Gitlinks lack a tracked `.gitmodules` URL mapping, so they were not replaced by guessed upstream sources. Packaged binaries were deliberately not executed and `pg-install` was omitted from sparse working tree.

README and source describe per-partition WAL headers/demux/write routing, **not an implemented election/commit protocol at this revision**. [Header interface](https://github.com/CyanPandas/ShardPG/blob/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3/pg-partdist-src/include/partition_wal_header.h#L1-L45), [extension wiring](https://github.com/CyanPandas/ShardPG/blob/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3/pg-partdist-src/src/pg_partdist.c#L1-L65). It is a useful log-partitioning precursor but cannot inherit [the other ShardPG repository's](../shardpg/README.md) RDL/membership conclusions. No code identity was assumed merely from project name.

Q1–Q3/Q8/Q13–Q17: row/partition WAL representation only; stable consensus, committed-prefix apply, promotion/repair, snapshots/membership/client semantics unestablished. Bounded tree/build/PartWAL inspection; no build/tests/services. Remaining: obtain explicit gitlink remotes if those exact PG/Citus revisions contain relevant patches; deeper PartWAL-only audit optional, not consensus coverage.

## Source/license boundary

- `CyanPandas/ShardPG`: public source; license evidence: no root license file identified; permission/terms not established.
