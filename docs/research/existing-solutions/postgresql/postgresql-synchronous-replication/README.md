# PostgreSQL synchronous physical replication

English | [Русский](README.ru.md)

Stock PostgreSQL 18.0 is a **comparison baseline**. Its native physical replication can wait for remote WAL durability or replay. It does not elect a primary, fence an old primary, or select a committed history.

- [Project overview](project-overview.md): scope, version and reference topology.
- [Analysis brief](analysis-brief.md): seven answers at a glance.
- [Architecture overview](architecture-overview.md): WAL, feedback and external role control.
- [Architecture analysis](architecture-analysis.md): six detailed answers and evidence.
- [User experience](user-experience.md): connections, sessions, transactions and lost replies.
- [Administrator experience](admin-experience.md): setup, diagnosis, promotion and repair.
- [Design takeaways](design-takeaways.md): local reuse, comparisons and proof obligations.
- [Experiments](experiments.md): prior results and planned baseline checks.
- [Adoption](adoption.md): fresh setup, migration and warehouse checks.

[Original study](../../postgresql-synchronous-replication.md) · [Common questions](../analysis-questions.md) · [Fixed comparison configuration](../../consensus-comparison.md#2-postgresql-baseline)
