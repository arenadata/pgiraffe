# Classification of Raft integration with PostgreSQL

English | [Русский](integration-classification.ru.md)

We classify **a solution's dependency on changes to PostgreSQL**: what must be installed, rebuilt and maintained when PG is upgraded. This is the shared classification for all project analyses.

| Class | Integration approach | PG source changes |
|---|---|---|
| **1. External integration** | Raft runs in external processes and uses an existing PostgreSQL build | No |
| **2. Stock extension interfaces** | Modules use existing PG extension mechanisms; external services may also be involved | No |
| **3. Integration interface patch** | Hooks or other integration points are added to the core to connect the implementation | Yes |
| **4. In-core implementation of mechanisms** | Patches directly implement part of Raft inside PostgreSQL | Yes |

## Application rules

- **Classify each project mode separately:** a solution may support several integration approaches. If one mode combines multiple classes, list them and explain each component's role.
- An extension or loadable module does not imply class 2: if the module needs new hooks supplied by a core patch, it belongs to class 3. Assess the patch's contents, not just its size.
- Unchanged source code does not imply unchanged PG operation. WAL I/O interception, process management and quorum waiting are described separately. Compatibility with PG versions and builds also requires separate evidence.
- The class describes the integration approach; it does not establish Raft correctness, data durability guarantees or project maturity. The consensus object is classified separately in the [solution registry](README.md).

Each project's `project-overview` records the mode, class, whether a PG patch and rebuild are required, loadable modules, the location of the Raft implementation and supporting code or documentation links. If evidence is insufficient, explicitly state: **not established**.

Example: [dirac/pg-raft](README.md#1-pg-raft--dirac) — FUSE belongs to class 1; WAL hooks belong to class 3.
