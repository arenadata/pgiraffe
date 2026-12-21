# PostgreSQL synchronous physical replication: project overview

English | [Русский](project-overview.ru.md)

Stock PostgreSQL provides physical WAL streaming and a per-transaction acknowledgement policy. A primary runs SQL and generates WAL. A physical standby stores and replays WAL. A separate operator or HA manager controls changes of primary. See the [component diagram](architecture-overview.md).

## 1. Scope and reference configuration

The source pin is PostgreSQL 18.0, `3d6a828938a5fa0444275d3d2f67b64ec3199eb7`, as in the [original study](../../postgresql-synchronous-replication.md). This baseline needs no extension or core patch.

Use the [fixed comparison topology](../../consensus-comparison.md#2-postgresql-baseline): primary A and direct physical standbys B and C in separate zones. Use logged tables, durable storage, `fsync=on`, `synchronous_commit=on` and `synchronous_standby_names='ANY 1 (b,c)'`. A successful normal write commit then waits for local flush and one eligible standby to flush. Other [modes](architecture-analysis.md#5-replication-and-wait-modes) change the wait conditions.

## 2. Evidence and limits

- **Documentation:** [PostgreSQL 18 standby operation](https://www.postgresql.org/docs/18/warm-standby.html) defines transport, standby recovery and synchronous replication.
- **Verified source:** the [detailed analysis](architecture-analysis.md) traces byte transfer, feedback and redo at the source pin.
- **Prior measurements:** [PostgreSQL 17.6 and 18.0 checks](experiments.md#1-prior-executed-checks) cover separate configurations. Neither measured failover or performance for the fixed topology.
- **Design constraint:** [PGiraffe must use Raft for inter-node replication](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft). Use this baseline to measure costs and clarify local PostgreSQL semantics. See [design takeaways](design-takeaways.md).
