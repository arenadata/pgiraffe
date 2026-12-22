# Postgres Pro BiHA

English | [Русский](README.ru.md)

**Classification: commercial HA comparison baseline.** BiHA uses Raft-based election concepts and native PostgreSQL physical streaming. Public evidence does not establish a Raft log for database changes.

**Evidence:** The public Enterprise 18 manual identifies itself as 18.6.0. No matching public implementation was available. No BiHA measurements are reported in this dossier. See the [original BiHA study](../../biha.md#1-findings) and the [documentary priority queue](../study-priorities.md#v-parallel-documentary-queue).

- [Project overview](project-overview.md): purpose, scope and components.
- [Analysis brief](analysis-brief.md): seven short answers.
- [Architecture overview](architecture-overview.md): control, WAL and client paths.
- [Architecture analysis](architecture-analysis.md): six detailed answers and evidence limits.
- [User experience](user-experience.md): endpoint, session, transaction and retry behavior.
- [Admin experience](admin-experience.md): setup, diagnosis, maintenance and recovery.
- [Design takeaways](design-takeaways.md): reuse, limits and open questions for pgiraffe.
- [Experiments](experiments.md): unexecuted tests for the critical boundaries.
- [Adoption](adoption.md): new installation and migration of a warehouse application.
