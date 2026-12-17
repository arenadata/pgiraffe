# Existing solutions

English | [Русский](README.ru.md)

Study existing architectures and identify mechanisms applicable to a Raft implementation for PostgreSQL.

## Research tracks

| Section | Scope |
| --- | --- |
| [PostgreSQL](postgresql/README.md) | Extensions, patches, forks, and external HA systems integrating PostgreSQL with Raft. |
| [Other databases](other-databases/README.md) | Databases and systems with WAL-like logs: the relationship between consensus, local storage, and recovery. |

Include open-source and commercial solutions. For closed-source components, explicitly state the limits of public information. Classify related architectures using other consensus algorithms separately.

## Stage 1: brief technical profiles

For each solution, record:

- Name, developer, purpose, and source availability.
- Research date, version, or commit.
- What Raft agrees on and the broad storage architecture.
- Verified mechanisms relevant to our project.
- Sources and questions for further investigation.

Place the overview profiles in the README for the corresponding research track.

## Stage 2: individual studies

Create a subdirectory with a stable name and its own README for each solution. Use a common outline:

1. **Logs:** Raft log contents, relationship to WAL, position mapping, and persistence.
2. **Commit and apply:** execution, publication of changes, barriers, and read guarantees.
3. **Recovery:** restart, divergent histories, snapshots, bootstrap, and node catch-up.
4. **Cluster membership:** adding and removing members, voting rights, elections, and leader changes.
5. **Clients:** connections, session state, uncertain operation outcomes, and safe retries.

Add separate Markdown files for code analysis and experiments as needed. Explain what PostgreSQL could adopt and which prerequisites it would require.
