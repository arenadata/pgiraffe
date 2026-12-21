# pgElephant/pgraft: Design takeaways

English | [Русский](design-takeaways.ru.md)

[Dossier](README.md) · [Architecture evidence](architecture-analysis.md#six-question-recheck) · [Test plans](experiments.md)

pgraft is a useful implementation example for storage and apply adapters. Its KV quorum cannot certify PostgreSQL WAL or SQL visibility.

## 1. Reuse

- Preserve term, vote and entries before sending dependent Raft messages. Keep the failed Ready and define retryable faults separately from storage faults that require recovery.
- Track log head, commit, queued work, actual effect, and durable effect progress separately. Expose the differences to operations.
- Bind a snapshot to its state-machine image, index, term, and voter set. Install the image before applying its tail. For pgiraffe, define the equivalent contract for a PostgreSQL image and its WAL history.
- Keep consensus identity outside data copied between nodes. Require admission after storage loss. The [admin trace](admin-experience.md#2-diagnose-and-recover) explains the backup and identity hazard.

**Basis:** [Storage and apply](architecture-analysis.md#1-raft-log-and-postgresql-wal), [snapshot and recovery](architecture-analysis.md#3-initial-state-and-catch-up).

## 2. Reject and test

Do not treat a queued effect as applied. Do not advance a saved KV cursor past a configuration entry unless recovery can restore that configuration. Do not treat leader discovery as a fence for PostgreSQL writes or rely on client retry without a durable request identity. These mechanisms do not meet the [one PostgreSQL service goal](../../../../project-principles.md#1-highest-priority-the-end-user-experience).

Open questions: Can restart recover the voter set after the KV cursor advances? Can a recipient resume a partially installed snapshot? How do client success, visibility and native SQL rollback relate under faults? The [experiment plans](experiments.md) test these cases without inferring results from library selection.

## 3. Comparison baselines

- [BiHA](../../biha.md#3-three-different-thresholds) is a PostgreSQL HA comparison baseline. Its study separates election, receipt, and write thresholds. pgraft's thresholds describe a KV group only.
- [Neon](../../neon.md#1-wal-and-durability) is a physical WAL durability baseline with separate safekeepers. Its acknowledgement refers to WAL bytes; pgraft acknowledges extension entries.
- [PolarDB](../../polardb.md#2-from-follower-disk-to-committed-wal) is a physical WAL consensus baseline. Its study connects a committed consensus position to native WAL. pgraft supplies no comparable mapping.

These are separate comparison architectures. pgraft is the embedded etcd Raft KV implementation in this dossier.
