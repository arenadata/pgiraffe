# pgElephant/pgraft: Project overview

English | [Русский](project-overview.ru.md)

[Dossier](README.md) · [Architecture](architecture-overview.md) · [Original study](../../pgelephant-pgraft.md#1-deployment-and-authority)

pgraft provides a replicated key/value (KV) API inside PostgreSQL. It elects a Raft leader for that API and provides SQL functions to inspect the group. Ordinary PostgreSQL tables retain their own storage, transactions, and WAL. Upstream explicitly [excludes SQL and DDL from replication](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L370-L378).

## 1. Programs

- **PostgreSQL and C extension:** PGXS installs the extension. A background worker at consistent state owns the Go library and serves shared-memory queues. SQL backends call extension functions. See the [original deployment trace](../../pgelephant-pgraft.md#1-deployment-and-authority).
- **Go shared library:** etcd Raft v3.6.0 runs inside the worker. pgraft supplies peer transport and stable storage. A separate etcd server is unnecessary. See [process layout](architecture-overview.md#1-process-layout).
- **State:** the library owns term, vote, log and snapshot metadata. The extension owns the KV image and effect progress. PostgreSQL owns native WAL and database files. See [commit and apply](architecture-analysis.md#1-raft-log-and-postgresql-wal).

## 2. Evidence and priority

The [P3 study priority](../study-priorities.md#p3-alternatives-and-additional-integration-paths) is the Go/C handoff, stable storage, and state-machine snapshots. The [deep review](architecture-analysis.md#immutable-evidence) uses `bc816afee21018a6836356fcc8d2cbf44753be54`. The [original study](../../pgelephant-pgraft.md) uses `835bf392357d0c3f16633d4323ffac78800d8023`. The pins differ at the critical failure boundaries.

The only recorded execution in this dossier is the [prior etcd Ready harness](experiments.md#1-prior-execution). The extension tests cited here are upstream test source. They are not results of this study.
