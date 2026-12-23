# PGiraffe

English | [Русский](README.ru.md)

Research and design notes on integrating Raft with PostgreSQL.

English notes use filenames without a language suffix; Russian versions use `.ru.md`. Keep both versions aligned when preparing changes for review.

## Research

- [Research tasks](tasks.md), linked to the [agreed product principles, priorities and architectural choices](../project-principles.md).
- [PostgreSQL high-availability cluster: components and architecture variants](postgresql-ha/architecture-overview.md) — introductory survey for task 2.
- [Existing solutions: research approach](existing-solutions/README.md).
- [PostgreSQL state before Raft commit: visibility, memory and disk](postgresql-internals/pre-raft-commit-state.md) — static source study for design question 1.
- [Raft for PostgreSQL](existing-solutions/postgresql/README.md).
- [Raft for other databases and systems with WAL-like logs](existing-solutions/other-databases/README.md).

First, compile overview inventories with brief technical profiles. Then create a separate subdirectory for each solution's detailed architectural study.

- [PostgreSQL source architecture comparison](existing-solutions/postgresql/architecture-comparison.md); [source registry/checkpoint](existing-solutions/postgresql/research-progress.md).

- [Architecture dossier quality recheck: completeness and corrections](existing-solutions/postgresql/quality-review.md).

## Writing guidelines

- Be concise, technically precise, and cite sources.
- Record the research date, product version, or source commit.
- Separate established facts, hypotheses, and open questions.
- State the basis for each conclusion: documentation, inspected code, or an experiment.
- Identify exactly what Raft agrees on: data, the log, or cluster management.
