# pg_auto_failover

English | [Русский](README.ru.md)

**Classification: PostgreSQL HA comparison baseline.** A separate monitor assigns roles, external keepers act on those assignments, and stock PostgreSQL streams physical WAL. There is no Raft log or voter set in this architecture.

| Document | Scope |
| --- | --- |
| [Project overview](project-overview.md) | Components, scope, and evidence |
| [Analysis brief](analysis-brief.md) | Six mechanism questions and one adoption question |
| [Architecture overview](architecture-overview.md) | Control, WAL, and client paths |
| [Architecture analysis](architecture-analysis.md) | Detailed answers, source evidence, and limits |
| [User experience](user-experience.md) | Connection selection, session loss, and uncertain COMMIT |
| [Administrator experience](admin-experience.md) | Setup, maintenance, diagnosis, and recovery |
| [Design takeaways](design-takeaways.md) | What PGiraffe can reuse and what it must replace |
| [Experiments](experiments.md) | Proposed fault schedules and pass criteria |
| [Adoption](adoption.md) | Fresh installation, in-place migration and warehouse checks |

Basis: [original study](../../pg-auto-failover.md), additional source review at [`12335c6834abd0a0c0c82112d5ec117d3ed60a7b`](https://github.com/citusdata/pg_auto_failover/tree/12335c6834abd0a0c0c82112d5ec117d3ed60a7b), and the [PostgreSQL 18.0 replication baseline](../../postgresql-synchronous-replication.md#1-what-the-baseline-provides). This dossier adds no runtime results.
