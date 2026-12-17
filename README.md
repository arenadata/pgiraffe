# pgiraffe

pgiraffe studies how PostgreSQL could use Raft to agree on a single history of physical write-ahead log (WAL) records. This repository contains research notes and experiments. There is no extension to install.

## Why study physical replication?

During an [archive outage](docs/architecture/replication-reliability.md#2-why-promotion-waited), promotion waited for timeline history after the cluster manager had selected a primary. Even a fast election leaves two questions. Which WAL must the new primary retain? When can a client safely see a change?

The [research goals](docs/architecture/replication-reliability.md#7-agreed-research-scope) cover three nodes in three availability zones. Preserve acknowledged commits across automatic failover. Prevent competing primaries from committing writes. Keep changes private to the writer until quorum commitment. Preserve backups, point-in-time recovery and SQL semantics.

## Proposed architecture

The [Raft model](docs/architecture/raft-state-mapping.md) treats each complete WAL record as one entry. Its end position is a candidate log index. Election terms remain separate from PostgreSQL timelines. The [glossary](GLOSSARY.md) distinguishes durable storage, consensus commitment, physical replay and SQL visibility.

For example, a primary can [write a page to disk](docs/research/postgresql-internals/speculative-pages.md) before the transaction commits. If the majority selects a different history, deleting WAL cannot restore that page. The [rejoin policy](docs/decisions/former-primary-rejoin.md) requires isolation and repair. The [bootstrap proposal](docs/recovery/follower-bootstrap.md) covers a different case: a new or lagging follower.

## Roadmap

1. Compare [committed-only replay](docs/reviews/commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo), [leader-only SQL](docs/architecture/speculative-replay.md) and [protected follower reads](docs/architecture/read-index-mvcc.md). The replay policy remains open. Test cleanup, full-page images, indexes, catalogs and DDL. Protect old versions even when no reader is active.
2. Model publication, read barriers, divergent histories and crash recovery in TLA+. Check three-node failures with TLC before implementation. Start with the [review findings](docs/reviews/commit-replication-recheck.md) and [promotion cases](docs/architecture/publication-and-promotion.md).
3. Use the [extension feasibility study](docs/architecture/extension-feasibility.md) to identify necessary core changes. Compare [read offloading](docs/architecture/follower-reads.md) and [state transfer](docs/experiments/state-transfer.md) against synchronous replication. Measure failover latency separately.

## Contribute research

Start with [Q1–Q20](docs/open-questions.md). For a proposed change, give a failure schedule, the expected result and a test. Trace the [page change](docs/research/postgresql-internals/wal-emission.md) and [transaction decision](docs/research/postgresql-internals/commit-replication.md) separately.

Compare [BiHA](docs/research/existing-solutions/biha.md), [Neon](docs/research/existing-solutions/neon.md) and [PolarDB](docs/research/existing-solutions/polardb.md) against the [same failure cases](docs/research/existing-solutions/consensus-comparison.md#8-log-alternatives-and-failure-tests). Distinguish vendor documentation, source findings, measurements and proposals. Link each code claim to the exact lines at a verified upstream commit.

The [research index](docs/research/README.md) ([Russian](docs/research/README.ru.md)) links to the broader [PostgreSQL solutions survey](docs/research/existing-solutions/postgresql/README.md), its [search log](docs/research/existing-solutions/postgresql/search-log.md), and the separate research direction for other database systems.

Record the server version, configuration, workload and limits of each experiment. The [snapshot tests](docs/architecture/read-index-mvcc.md#4-two-postgresql-180-experiments) and [donor trials](docs/experiments/reusable-snapshots.md#4-local-donor-comparison) used stock PostgreSQL 18.0 (`REL_18_0`). They do not measure a Raft implementation.
