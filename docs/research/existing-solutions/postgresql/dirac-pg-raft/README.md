# dirac/pg-raft

[Directory structure and document purposes](#dossier-structure-and-navigation).

[Brief dossier: short technical answers to all six key questions](analysis-brief.md).

[Start here: project purpose, programs and data path](project-overview.md).

[Architectural takeaways for PGiraffe: useful ideas, limitations and open questions](design-takeaways.md).

Usage models: [user experience](user-experience.md) and [deployment and administration experience](admin-experience.md).

[Experiment plan: Figure 8, fsync / sync_rep and the former primary’s return](experiments.md).

**Deep recheck, 2026-12-18:** The deep trace distinguishes fsync and sync_rep barriers and follows ledger install/restart plus needs_backup admission. Physical restore uses in-place rsync without explicit sync in that copy path; speculative-page repair and interrupted restore remain fault-test obligations.

**Shared-framework recheck, 2026-12-21:** [coverage and remaining checks](architecture-analysis.md#coverage-of-the-six-analysis-questions). Client failover, physical bootstrap and fixed membership were clarified; [six upstream cases and a libpq scenario](experiments/lifecycle/README.md) were executed.

**Static recheck, 2026-12-22:** [open-question register and source answers](source-verification.md). CLOG/checkpoint, bulk/2PC, Figure 8, recovery, reads and operational limits; no new runs.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

[Commit-barrier and replication analysis](commit-barrier-analysis.md): [short answer to Question 1](commit-barrier-analysis.md#question-1), [answer to Question 5](commit-barrier-analysis.md#question-5), the quorum → WAL → PG permission chain, native PG18.7 callers and build/runtime evidence.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dirac--pg-raft`. No upstream files changed.

## Dossier structure and navigation

The directory contains 54 files: 24 root Markdown documents, 10 files in `diagrams/`, 11 in `experiments/commit-barrier/`, 5 in `experiments/lifecycle/` and 4 in `experiments/user-experience/`. The tree shows English `*.md` names; each has a Russian `*.ru.md` counterpart. Asterisks denote file families. Architectural SVG/PNG files have RU/EN versions; the Figure 8 illustration is shared.

```text
dirac-pg-raft/
├── README.md
├── project-overview.md
├── analysis-brief.md
├── architecture-overview.md
├── architecture-analysis.md
├── source-verification.md
├── user-experience.md
├── admin-experience.md
├── design-takeaways.md
├── experiments.md
├── commit-barrier-analysis.md
├── diagram-review.md
├── diagrams/
│   ├── build_architecture.py
│   ├── architecture-fuse*.svg / architecture-fuse*.png
│   ├── architecture-hook*.svg / architecture-hook*.png
│   └── raft-figure-8.png
└── experiments/
    ├── commit-barrier/
    │   ├── README.md
    │   ├── *_probe.cc / *_probe.py
    │   └── *.json
    ├── lifecycle/
    │   ├── README.md
    │   ├── client_lifecycle_probe.cc
    │   ├── client_lifecycle_probe.py
    │   └── results.json
    └── user-experience/
        ├── README.md
        ├── user_experience_probe.py
        └── results.json
```

### Document purposes

“Core” documents have the same purposes and names across solutions. “Focused” and “review” items are additional materials listed in each project's README.

| Document | Question answered | Place in the structure |
| --- | --- | --- |
| [README](README.md) | What was studied, where is it documented, which revision was used and what are the limits? | Core; dossier entry point |
| [project-overview](project-overview.md) | What is the project, what problems does it solve, which programs compose it and how does it integrate with PG? | Core; introduction to the solution |
| [analysis-brief](analysis-brief.md) | What are the short technical answers to all six shared questions? | Core; summary linked to details |
| [architecture-overview](architecture-overview.md) | How are processes, components and data flows arranged in FUSE and hooks? | Core; visual architecture |
| [architecture-analysis](architecture-analysis.md) | How do protocol, state, bootstrap, membership, client failover and PG role transitions work? | Core; detailed analysis and open checks |
| [source-verification](source-verification.md) | Which earlier gaps are closed by code, which features are absent and what remains unproved? | Source review; S01–S26 register, PG write paths, Figure 8 and Q1–Q20 map |
| [user-experience](user-experience.md) | How closely does application behavior resemble a single PG, including failures? | Core; source analysis and targeted PG/libpq scenarios, with open questions |
| [admin-experience](admin-experience.md) | How is the cluster installed, configured, operated, upgraded and recovered? | Core; source- and existing-test-based scenarios: distribution, configuration, lifecycle, backup/recovery, membership and upgrade limits |
| [design-takeaways](design-takeaways.md) | Which ideas, risks and constraints matter for PGiraffe's design? | Core; hybrid replication, WAL flush control, log representations and PGDATA recovery |
| [experiments](experiments.md) | What remains to test, with which scenario and criteria? | Core; unexecuted Figure 8 plan |
| [commit-barrier-analysis](commit-barrier-analysis.md) | Where is the Raft commit barrier, and how does it relate to WAL/redo, the four modes and PGDATA recovery? | Focused analysis; details for Questions 1 and 5 |
| [diagram-review](diagram-review.md) | What source evidence supports diagram blocks/arrows, and which simplifications are valid? | Source review of the visual architecture |

Short reading route: **project-overview → analysis-brief → architecture-overview → architecture-analysis**. For WAL boundaries and waits, read commit-barrier-analysis; for implications for our project, read design-takeaways. The six [Analysis Questions](../analysis-questions.md) use different numbering from the additional Q1–Q20 list in the architecture analysis.

### Illustrations and executed checks

| Path | Contents |
| --- | --- |
| [diagrams/build_architecture.py](diagrams/build_architecture.py) | Shared generator source for FUSE/hooks architecture diagrams in RU/EN |
| `diagrams/architecture-fuse*`, `diagrams/architecture-hook*` | Eight SVG/PNG files: two modes × two languages × two formats; SVG includes source links |
| [diagrams/raft-figure-8.png](diagrams/raft-figure-8.png) | Raft-paper illustration for the experiment plan |
| [experiments/commit-barrier/README](experiments/commit-barrier/README.md) | Executed barrier checks, evidence limits and reproduction |
| `experiments/commit-barrier/*_probe.*` | `tracker_barrier_probe.cc`: Raft/tracker waits; `fuse_barrier_probe.cc`: FUSE callbacks; `native_hook_probe.py`: PG callers and hook waits |
| `experiments/commit-barrier/*.json` | `evidence-summary`: build and scope; `component-results`: component tests; `node-smoke-results`: four-mode cluster runs; `native-results`: PG probes; `native-source-checks`: PG source verification; `fuse-results`: FUSE probe |
| [experiments/lifecycle/README](experiments/lifecycle/README.md) | Executed proxy, `needs_backup`, backup/restore, member-return and libpq handover checks |
| [experiments/lifecycle/client_lifecycle_probe.cc](experiments/lifecycle/client_lifecycle_probe.cc), [Python controller](experiments/lifecycle/client_lifecycle_probe.py) | Isolated PG cluster with a proxy, and client-session checks during controlled stepdown |
| [experiments/lifecycle/results.json](experiments/lifecycle/results.json) | Results of six upstream cases and a libpq scenario, configuration and limitations |
| [experiments/user-experience/README](experiments/user-experience/README.md) | Ordinary SQL, extended protocol, COPY, cancel, SCRAM/TLS, session state and controlled handover on actual PG; [controller](experiments/user-experience/user_experience_probe.py) and [results](experiments/user-experience/results.json) |

**`experiments.md` is a plan; `experiments/<topic>/` contains executed-check artifacts.** The saved runs do not reproduce Figure 8. Full source checkouts, builds and logs live in the external research cache; experiment READMEs record exact paths and versions.

### Reusing the structure for other solutions

Keep the core document purposes/names, RU/EN pairs, and `diagrams/` and `experiments/<topic>/` directories. Summarize shared questions in analysis-brief, detailed mechanisms in architecture-analysis, and implications for PGiraffe in design-takeaways. Put focused studies in separate `<topic>-analysis.md` files and list them in the README map. State “outline”, “plan”, “source-verified” and “experiment-verified” statuses explicitly; missing mechanisms or information are also answers.

## Finding and scope

Direct physical-WAL integration with a custom C++ Raft engine. This is not SQL-command replication. One Raft entry describes a WAL operation and can carry a byte range, not necessarily one complete PostgreSQL record. The current storage is a ledger containing entry metadata and WAL payload; `raft/wal` is a derived, committed materialization. Do not equate its layout with PGiraffe's one-record/one-entry proposal.

```text
PostgreSQL pg_wal -> FUSE or patched WAL hooks -> NodeWalTracker
                  -> Raft ledger (index, term, operation, WAL bytes)
                  -> quorum -> materialize raft/wal -> local WAL sender
                                                    -> standby WAL receiver/redo
```

## Persistence and Raft rules

- `leader_sync=false` and `follower_sync=false` are defaults. They allow acknowledgements without a durable ledger flush; background sync is weaker than Figure 2's stable-storage requirement. For a durable-quorum comparison enable both. This is a configuration finding, not a measured loss. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)
- Term/vote use checked replacement files: write temporary file, fsync, rename and sync parent directory. `TermFile::vote` refuses a different vote in the same term and persists before updating memory. This storage is separate from replaceable WAL. [src/raft/ledger.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963)
- RequestVote compares `(lastTerm,lastIndex)` lexicographically. Election adds a current-term empty entry. This addresses §5.4.2 without first requiring PostgreSQL promotion to generate a term marker. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754)
- Append verifies the predecessor through the ledger adapter; with follower sync enabled it syncs before success. The leader counts its own `durable_idx`, requires the candidate commit entry's term to equal its leadership term, then applies in order. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274)
- Membership is fixed by the configured server list. Safe online reconfiguration is absent from the inspected Raft/config paths; `needs_backup` does not exclude a member from voting. [Evidence](architecture-analysis.md#membership).

## PostgreSQL integration and visibility

`async_publish` batches pending byte ranges. In default `commit_wait="fsync"`, `async_fsync` completes only after the Raft handler succeeds. This places a network wait in PostgreSQL's WAL-flush path. The primary has already executed SQL and changed shared pages; it does not execute SQL from committed Raft entries. In `sync_rep` mode the flush callback can complete after local append and the SQL commit waits elsewhere. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)

For FUSE plus `sync_rep`, a synthetic standby feeds committed progress into native synchronous replication. The author's config explicitly notes cancellation can expose a locally committed transaction before quorum. Hook mode adds a PG patch and an uninterruptible request-based commit wait, but a session using `synchronous_commit=local/off` can skip the patched call. PREPARE/COMMIT PREPARED/ROLLBACK PREPARED callers are now [traced statically](source-verification.md#pg-paths); runtime and full page-lifecycle guarantees are not established. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) [src/pg_raft_wal/pg_raft_wal.c](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L284) [patch](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163)

Committed application writes WAL bytes before notifying the node. `Node::on_applied` advances local senders using the committed flush position. Thus consensus-replica receipt and PostgreSQL standby replay are different stages; this implementation can keep uncommitted payload out of an ordinary standby's input. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485)

## Promotion, repair, snapshots and clients

Promotion waits for the local standby to receive and flush through the selected WAL, installs committed history files, promotes and waits for the new history to commit. A checkpoint is attempted before declaring service; its failure is only logged. Leadership loss fences the tracker and kills PostgreSQL. Rejoin rebuilds `pg_wal` and restarts as standby, falling back to backup when needed. [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

**Unresolved repair obligation:** WAL reconstruction alone cannot erase divergent relation pages. In flush-gated mode, test whether every permanent write path is protected. In `sync_rep` mode, inject a checkpoint after the local flush returns but before quorum; kill, rejoin and verify actual rows, indexes and transaction status. The inspected restart path does not call `pg_rewind`; do not infer general physical undo from successful WAL replacement. This is a derived fault scenario, not an observed corruption. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

Snapshot transfer installs ledger state and cooperates with a separate physical backup/restore. Compaction is constrained by applied/checkpoint state; the Raft snapshot is not simply a PostgreSQL checkpoint. Verify interrupted image installation and preservation of local vote separately. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1310-L1385)

The proxy cuts existing main-port bridges on primary change. It does not migrate open SQL transactions or deduplicate arbitrary SQL retries. A lost commit reply remains an uncertain outcome. No request-bound SQL ReadIndex barrier was established in the inspected proxy/raft paths. [src/proxy/proxy.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457)

## Validation and relevance

The initial review was static. The subsequent commit-barrier review built PG18.7 and the C++ components: 56 component cases and the upstream three-node test in all four modes passed. Power-loss tests and complete speculative-PGDATA repair remain untested; the new report states the exact validation scope.

For PGiraffe: Q1–Q10 gain a concrete comparison with an operation/payload ledger and independent current-term no-op; Q11/Q14 require page-level rejoin evidence; Q15 gains backup-plus-log installation; Q16/Q17 gain separate receipt, commitment and physical replay. Next discriminating tests: durable flags versus majority power loss; cancellation/settings bypass; checkpoint before quorum in `sync_rep`; repeated promotion without the archive; stale-primary reads; interrupted snapshot install. Full protocol correctness remains unproven; dynamic membership is not implemented in this revision.

## Source/license boundary

- `dirac/pg-raft`: public source; license evidence: [LICENSE (MIT)](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/LICENSE).
