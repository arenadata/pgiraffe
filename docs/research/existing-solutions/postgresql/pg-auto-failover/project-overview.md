# pg_auto_failover: project overview

English | [Русский](project-overview.ru.md)

pg_auto_failover manages primary and standby roles around stock PostgreSQL. It combines a [monitor and keepers](architecture-overview.md#1-components-and-paths) with [native physical replication](architecture-analysis.md#5-replication-modes-and-acknowledgements). Applications connect directly to PostgreSQL using [client-side host selection](user-experience.md#1-connection-and-failover).

## 1. Scope and components

The monitor runs the `pgautofailover` extension in a separate PostgreSQL instance. Its formation groups related services; the data nodes in one group share a primary/standby history. Each data host runs `pg_autoctl` as keeper. The keeper reports local state and carries out monitor assignments. PostgreSQL handles SQL, WAL and physical redo. Study scope: one formation and one PostgreSQL group without Citus. The monitor is an authority for role assignments and does not provide an additional copy of application WAL.

**Sources:** [Original study: deployment and authority](../../pg-auto-failover.md#1-decision), [monitor and keeper roles](../../pg-auto-failover.md#2-authority-and-fencing).

## 2. Research status

This is a public-source HA baseline with a [PostgreSQL License](https://github.com/citusdata/pg_auto_failover/blob/12335c6834abd0a0c0c82112d5ec117d3ed60a7b/LICENSE#L1-L13). Its value is the separation of health, role assignment, promotion eligibility, synchronous ACK eligibility and client admission. It is not in the [prioritized Raft queue](../study-priorities.md). Compare it with the [Dirac WAL/Raft integration](../dirac-pg-raft/analysis-brief.md#6-what-exactly-is-stored-and-replicated-in-the-raft-log).

The [source trace](architecture-analysis.md) applies to the [pinned revisions](README.md). The [fault schedules](experiments.md) remain open. No release support, current maintenance status, performance or production reliability was assessed.
