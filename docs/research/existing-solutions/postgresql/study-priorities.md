# Study priorities for PostgreSQL consensus solutions

English | [Русский](study-priorities.ru.md)

2026-12-18. Working queue by **value for PGiraffe design**. Accounts for all 58 dossiers/59 checkouts in the [manifest](source-manifest.json), including analogues, forks and exclusions, plus documentary products/claims from the inventory. This prioritizes research; mechanism evidence remains separate in the [quality recheck](architecture-recheck.md). Upstream freshness/operability is not reassessed here: judgments concern inspected pins and versions.

## Reading the priorities

Order follows relevance to our questions, incremental value after earlier projects and ability to verify a mechanism from accessible material. Complexity bounds initial reading scope; it does not by itself reduce architectural relevance. Key questions: authoritative history/WAL; durable ACK; quorum commit/publication; election/data eligibility; fencing/rejoin; snapshot/bootstrap/membership; reads and unknown request outcome.

Groups P1→P7 decrease in current need for deeper study. P1–P5 rows are also ordered; this is a working tie-break, not a numerical quality difference. Languages describe inspected integration components, including native hooks, rather than vendored PG/UI size. Language is a separate scheduling filter; utility does not depend on an assumed reader language proficiency. A library, recent commit or long dossier alone does not raise priority.

[Architecture comparison](architecture-comparison.md) explains families; [coverage](deep-coverage.md) and [sources](source-manifest.json) record limits. Start with the dossier, then inspect modules for a concrete open question.

## P1. Base architectures — read first

Five priority projects cover consensus with WAL/PartWAL, metadata and HA. ShardPG belongs here for its direct Raft/PG integration; select modules to bound its multi-group complexity. Neon and open PolarDB are Paxos-derived analogues, not vanilla Raft.

| No. | Project / language | What to extract | Limit / deepening condition |
|---|---|---|---|
| 1 | [dirac/pg-raft](dirac-pg-raft/architecture-analysis.md) — C++ / C | Direct WAL→Raft ledger→committed WAL. Compare fsync/sync_rep, independent term start and replay boundary. | Start with write/restart; sync flags, speculative pages and physical restore remain proof obligations. |
| 2 | [ShardPG / pg_partdist](shardpg/architecture-analysis.md) — C / SQL | PartWAL/RDL, durable physical evidence, native PREPARE/verdicts, staged baseline and admission. | Read WAL/RDL, durable ACK and baseline first, then native 2PC/multiple groups. Transport/concurrency coverage is partial. |
| 3 | [Neon safekeepers](neon-safekeepers/architecture-analysis.md) — Rust / C | Raw WAL plus acceptor term/history metadata, separate from SQL execution. Examine durable ACK, PG feedback and chosen-history recovery. | Paxos-derived analogue. Safekeeper send cap does not prove pageserver publication; compute/retention/member lifecycle remains partial. |
| 4 | [PolarDB open X-Paxos](polardb-x-paxos/architecture-analysis.md) — C / C++ | Native WAL plus consensus-position log; physical flush→descriptor ACK and core XLogFlush/recovery. | Separate from closed Parallel-RAFT. Known metadata-fsync boundary and special modes require their own checks. |
| 5 | [Patroni](patroni-raft/architecture-analysis.md) — Python | Control consensus with native SyncRep: data/election-set intersection, policy transitions and catch-up before relaxing a rule. | Priority concerns HA/quorum. Raft DCS is marked [deprecated](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/ENVIRONMENT.rst#L139-L145) in inspected documentation; the PySyncObj0.3.8 finding is version-scoped. |

## P2. Key specialized mechanisms

Choose by current problem: distributed verdict/bootstrap, quorum transitions, atomic apply or enforcement. After comparing base architectures, extract the specific contract of the mechanism needed.

| No. | Project / language | What to extract | Limit / deepening condition |
|---|---|---|---|
| 6 | [Multigres](multigres/architecture-analysis.md) — Go / SQL | Durable promises, outgoing/Both/incoming policy, proposal/decision and reconfirmation of unfinished transitions. | Own protocol. Valuable for quorum changes; do not import Figure 2 properties automatically. |
| 7 | [pg_broker](pg-broker/architecture-analysis.md) — Rust / SQL | Atomic effect/applied LogId/result, writer epochs and confirmed SQL COMMIT before storage callback. | Local adapter without complete distributed runtime. Extract the contract, not whole-PG replication. |
| 8 | [pgbattery](pgbattery/architecture-analysis.md) — Rust / SQL | Fixed-set data/election intersection, sync↔async transitions, lease/hold-down and gateway failover. | Async fallback changes RPO; initial opening, ongoing authority and attempted backend eviction are distinct guarantees. |
| 9 | [seraphico/pg-ha](seraphico-pg-ha/architecture-analysis.md) — Rust / SQL | Pending policy→reload/readback→flush mark/catch-up; order before treating a sync set as effective. | Useful transition-machine implementation; separate FSM/progress files require restart reconciliation. |
| 10 | [ClusterGuard-HA](clusterguard-ha/architecture-analysis.md) — Go | Control-read barrier, fence→verify→authorize→promote, partial outcomes and repair fallback. | Agent timing and last sampled LSN do not replace proof of last-ACK history or old-PG stop. |
| 11 | [pg-agent-rs](pg-agent-rs/architecture-analysis.md) — Rust / SQL | Walreceiver freeze, stable positions before lease CAS, owner/FSM persistence and RoleExecutor actions. | Check supported topology/ANY1 intersection, stop errors and two-write snapshot installation. |

## P3. Alternatives and additional integration paths

Raise to P2 when the command/decision/control/proxy path is selected or a concrete bootstrap/client question arises. Implementation limits do not erase the architectural alternative.

| No. | Project / language | What to extract | Limit / deepening condition |
|---|---|---|---|
| 12 | [ProtectDB](protectdb/architecture-analysis.md) — C++ / C / SQL | Alternative to physical WAL: consensus SQL batches before execution, deterministic workers and local WAL. | Deepen when considering command replication. Missing apply-ledger source blocks atomic SQL-recovery claims. |
| 13 | [Orochi DB](orochi-db/architecture-analysis.md) — C / SQL | Transaction decision log with native prepared participants: separate durable verdict from participant COMMIT. | Default stubs, disconnected worker/backend/RPC and fail-open branch: study prerequisites, not a ready 2PC reference. |
| 14 | [Stolon](stolon/architecture-analysis.md) — Go | Another control/data split: desired generations, old/new sync sets, keeper and proxy. | After Patroni: incremental value in reconciliation; full restart/rejoin and direct-client fencing remain partial. |
| 15 | [HyperionDB / pg_replica](hyperiondb/architecture-analysis.md) — Rust / shell | Native PG through extension/control state, rejoin and watchdog helpers; examine restart/control/data order. | Shipped helpers have stop/poll/start error boundaries; deployment selection and outer reconciliation remain unknown/partial. |
| 16 | [VALKV-LABS/pgcluster](valkv-pgcluster/architecture-analysis.md) — Rust / SQL | SyncStrict queries all possible ACK holders; promotion precedes SetPrimary and a separate agent watchdog. | Compare availability cost; memory-only compacted FSM and probe/stop errors limit use as a reference. |
| 17 | [dreamoutbox/postgresql-raft-extension](dreamoutbox-pg-raft/architecture-analysis.md) — C / shell | PG worker and file-backed control PRIMARY, current-term decision before native promotion and quorum-sync settings. | Useful for extension feasibility. Persistence/config/fence errors and TLI ranking do not establish overall safety. |
| 18 | [DB Branch](db-branch/architecture-analysis.md) — Go | Image transfer→receipt re-enumeration→catalog AddReplica; separate catalog consensus from data copy. | Read for bootstrap. Physical-image consistency/durability and admission still require verification. |
| 19 | [pgElephant/pgraft](pgelephant-pgraft/architecture-analysis.md) — Go / C | etcd Ready→durable adapter→Go/C handoff→KV apply; callback, Advance and snapshot payload contract. | Replicates KV, not arbitrary SQL. Error evidence exists; startup/apply recovery is incomplete. |
| 20 | [quan-postgres-db](quan-postgres-db/architecture-analysis.md) — Rust / Go | Rust archive-fed WAL experiment and separate Go file-WAL line; receipt/commit/apply and suffix matching. | No established SQL commit gate. Read the relevant module; Go reopen PASS does not certify Rust/PG consensus. |
| 21 | [Shahrah](shahrah/architecture-analysis.md) — Rust | Replicated routing metadata, topology snapshots, relocation notices and cache invalidation. | Prioritize for proxy/sharding choices; control authority does not certify SQL relocation/transaction outcome. |
| 22 | [PgVisor](pgvisor/architecture-analysis.md) — Rust | Actual runtime wiring, lost-reply write retry and ignored stop failure before clearing PGDATA. | Active HTTP elections with unused Raft components. Extract client/fencing schedules, not a running Raft runtime. |

## P4. Forks — read the delta after the parent

Evaluate changes against the already-read parent. Fork status alone sets no priority: a concrete delta rises with the parent question it changes. Each fork has its own pin; conclusions do not transfer automatically.

| No. | Project / language | What to extract | Limit / deepening condition |
|---|---|---|---|
| 23 | [Metatroni](metatroni/architecture-analysis.md) — Python | Delta to Patroni: older quorum/readiness guards and missing newer catch-up conditions. | Read after the parent for a specific transition; avoid repeating shared code. |
| 24 | [armantarkhanian/pg-raft](hyperiondb-fork/architecture-analysis.md) — Rust / shell | Delta to HyperionDB: supervisor, watchdog and rejoin scripts with identical control store. | Do not confuse with dirac. Store identity does not establish identical lifecycle or inherited fixes. |
| 25 | [antioff/pgraft](antioff-pgraft/architecture-analysis.md) — Go / C | Historical Go/C handoff and difference from standalone pgraft; build/producer/consumer checks. | Commit-to-SQL bridge is absent at the pin. Deepen for a specific delta or a newly connected path. |

## P5. Diagnostic examples and limited prototypes

Use existing analyses as failure/adapter-contract checklists. Start another full audit for a specific question or newly connected implementation.

| No. | Project / language | What to extract | Limit / deepening condition |
|---|---|---|---|
| 26 | [Geryon](geryon/architecture-analysis.md) — Go | Distinguish proposal acceptance, quorum commit and successful apply; real vote/suffix restart counterexamples. | Proxy control, not PG data consensus. Useful fault-test checklist after the main models. |
| 27 | [PgFacade](pgfacade/architecture-analysis.md) — Java | Control metadata, prefix apply, conflict replacement, snapshot chunks and orchestration side effects. | Volatile state and identified protocol gaps; study concrete failures, not a ready PG-Raft architecture. |
| 28 | [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/architecture-analysis.md) — C | Database-connected worker, libpq/shared queue and local catalog persistence; native tuple-update pitfall. | Historical incomplete append/proposal; vote column is not replaced. Use for extension/ACK checklist. |
| 29 | [pgElephant/RAM](pgelephant-ram/architecture-analysis.md) — C / Go | Bundled versus standalone engine, vote versus leader ID, daemon quorum versus data eligibility. | MemoryStorage and incomplete final PG-action trace. Raise priority for a ramd-like controller. |
| 30 | [RaftWithPostgresAsStore](raft-with-postgres-as-store/architecture-analysis.md) — Go | Local SQL storage adapter and exact HashiCorp StableStore contract for byte-valued vote identity. | Adapter incompatibilities identified. Read to validate an adapter, not whole-PG replication. |
| 31 | [libraft PostgreSQL adapter](libraft-postgresql/architecture-analysis.md) — Haskell / SQL | Current-term commit rule, SQL log ordering and composition of local persistence/FSM. | Historical library; enclosing transaction/FSM lifecycle is partial. PG-backed storage is represented above; read for a specific adapter/protocol question. |
| 32 | [euforia/sql-raft](sql-raft/architecture-analysis.md) — Go | Role events→resource actions, timer retry, PGDATA reuse and independent control FSM. | Exact historical dependency unresolved; no complete admission/repair proof. |
| 33 | [vontikov/pgcluster](vontikov-pgcluster/architecture-analysis.md) — Go | External lease/session loss while PG remains alive; promotion/control publication and follow/base copy. | After modern HA examples: backup/retry lifecycle is partial and external server contract is unestablished. |
| 34 | [Hanzo SQLHA](hanzo-sqlha/architecture-analysis.md) — Go / SQL | External Kine CAS, runtime candidate discovery, fence row and gateway authority. | Main has no candidate provider; default strict mode refuses. External server protocol/dependencies limit analysis. |
| 35 | [Gorgona GFM](gorgona/architecture-analysis.md) — Python / shell | Custom epoch/timing protocol and attempted stop versus fenced flag. | No replicated Raft log. Scoped negative HA example; protocol proof is separate. |
| 36 | [pgElephant/pgControlPlane](pg-control-plane/architecture-analysis.md) — Go | Build-selected executable versus prototype; catalog role versus completed PG action. | Selected reconciler fails compilation, demote is a stub and no own Raft is established. Revisit when this scope changes. |
| 37 | [pg_leader](pg-leader/architecture-analysis.md) — C | Minimal election/shared-memory/socket integration; leader variable versus PG promotion. | No data log/apply/promote or durable vote. Low incremental value for the core design. |
| 38 | [AlohaDB Raft prototype](alohadb/architecture-analysis.md) — C | Native WAL metadata/term-map ideas and initialization/tick/waiter wiring. | Operational Raft path is disconnected; neither judge the whole product nor treat this prototype as ready WAL consensus. |
| 39 | [raft-postgres-wrapper](raft-postgres-wrapper/architecture-analysis.md) — Python | Minimal incorrect ACK counting, leader-only SQL effect and cursor-before-effect example. | Volatile prototype without replicated PG FSM. Retain lessons/tests; deepen for a specific failure. |

## P6. Adjacent components — conditionally

These 5 registry entries inform a specific layer or historical comparison; they do not add five working PG-Raft engines.

| Project | When to read / why below the main queue |
|---|---|
| [OrioleDB](orioledb/README.md) | Row-level WAL/storage substrate; read for representation or OrioleDB integration. A shipped Raft engine is not established. |
| [CyanPandas/ShardPG](cyanpandas-shardpg/README.md) | PartWAL history; revisit a specific delta after newer ShardPG. Gitlink remotes are unresolved. |
| [Canonical watcher](canonical-watcher/README.md) | Witness packaging/deployment after Patroni; wrapper does not establish protocol or exact internal version. |
| [RALE](rale/README.md) | Standalone coordination/log library; read for a control substrate. No PG adapter established. |
| [Cabinet](cabinet/README.md) | Weighted-consensus benchmark; relevant to weighted quorum/performance methodology, not native PG WAL replication. |

## P7. Parked: no relevant working PG-Raft path established

These 13 entries remain for completeness and to avoid rediscovery. Boundaries concern inspected source scope, not every product feature. No reading order is assigned within this segment until a relevant implementation is established.

| Entry | Reason / revisit condition |
|---|---|
| [Negroni](negroni/README.md) | No wired Raft backend at the pin; revisit when implementation appears. |
| [Omnigres](omnigres/README.md) | Public Raft module unestablished; require concrete source/component and runtime path. |
| [pg-ha-orchestrator](pg-ha-orchestrator/README.md) | Integer-FSM Raft, planned PG integration; revisit after a PG path exists. |
| [mha4rdb](mha4rdb/README.md) | Design-only with unavailable Vastbase engine; require a concrete accessible component. |
| [pgex](pgex/README.md) | README-only plan; no implementation code in the inspected tree. |
| [dcdr](dcdr/README.md) | Inspected FSM uses SQLite; move to the other research track if relevant. |
| [Lapidus](lapidus/README.md) | CDC consumer; does not implement consensus. |
| [Diplomat](diplomat/README.md) | Consul HTTP client; not PG consensus integration. |
| [TurboDB](turbodb/README.md) | PG client/ORM path; consensus unestablished. |
| [SRAFT](sraft/README.md) | Firmware consensus; PostgreSQL is a telemetry sink. |
| [Cauchy](cauchy/README.md) | CRDT, not Raft; PG adapter unestablished. |
| [raftlab-nestjs-sequelize-pg](raftlab-nestjs/README.md) | CRUD/name match; no established consensus protocol. |
| [vec-h](vec-h/README.md) | GPU RAFT/ANN name collision with the consensus algorithm. |

## V. Parallel documentary queue

Conceptual relevance can be high while internal source is unavailable. This orders documentation reading/vendor questions, not code checkouts. PgDog is the remaining 58th dossier; CE/Helm form one EE-engine boundary. The other four products have discovery profiles outside the 59 source checkouts.

| Order | Solution | Valuable question | Boundary |
|---|---|---|---|
| V1 | [BiHA / Postgres Pro](../biha.md) | Native streaming/SyncRep, data eligibility, membership, bootstrap and client/Proxima failover | Public Enterprise 18 materials reviewed; internal ACK/restart/fencing contracts not source-verified. |
| V2 | [PGD / EDB](closed-implementation-boundaries.md) | Raft transaction verdict with logical replication/internal 2PC, reconciliation, durable/visible scopes | Version 6.4 reviewed; do not infer WAL-entry consensus or internal adapters from documentation. |
| V3 | [PolarDB Enterprise Parallel-RAFT](closed-implementation-boundaries.md) | Distributed-storage consensus below PG compute | Separate closed component; open X-Paxos does not disclose its implementation. |
| V4 | [PgDog EE and public packaging](pgdog/README.md) | Proxy/control consensus, client failover and session/outcome boundary | Public CE/chart do not expose EE engine. Read known limits; deepen with source/specification access. |
| V5 | [HighGo HA](closed-implementation-boundaries.md) | External Raft KV with native streaming/VIP: authority/data separation | Exact component/version and internal guarantees unestablished; fewer public details. |

## Other pointers retained from the inventory

- **KingbaseES V9:** the [vendor claim](README.md#candidates-plans-and-insufficiently-supported-claims) remains preliminary. Establish component/version/protocol first; a separate code-reading queue is not yet justified.
- **Built-in Raft proposal and external timeline patch:** [upstream discussions](README.md#candidates-plans-and-insufficiently-supported-claims) form a separate PGiraffe prerequisite track. Compare API/promote/timeline proposals with the chosen design; a discussion is not a released engine.
- **openGauss DCF, MogDB DCF, Postgres Pro multimaster:** [Paxos-derived/adjacent pointers](README.md#related-architectures-not-standard-raft-for-pg). Establish exact protocol/component/version before a source-analysis queue; keep BiHA/multimaster and Raft/Paxos distinct.
- **YugabyteDB, CockroachDB, WaterbugDB and derivatives, Egres, OmniKV, memdb, distsql, QRDB:** [second research track](../other-databases/README.md). Their architectures inform the later DB/WAL-like-engine comparison; they do not add inspected native-PG integrations to this registry.

## Applying the queue

First cycle: five P1 dossiers, with documentary BiHA/PGD questions in parallel. Produce one table: **history object → durable ACK → commitment/publication → candidate eligibility → fence/repair → bootstrap/membership**, with source and remaining question per cell. Then select the relevant P2 mechanism. This reuses the corpus and bounds simultaneously open codebases.

Language tags estimate reading cost. Freshness needs separate inspection of consensus/integration-module changes, target PG, reproducible builds and significant fixes. Last commit of an entire fork/README does not establish mechanism freshness. No new upstream freshness audit was performed here.

Revisit priority when PGiraffe's goal changes: command replication raises ProtectDB/Orochi/PGD, detailed distributed-group questions deepen ShardPG/Multigres, proxy/client continuity raises pgbattery/PgVisor/Shahrah/PgDog, alternative storage raises OrioleDB/track2. Newly accessible code or resolved evidence boundaries also change priorities. A defect alone neither erases research value nor makes an implementation a recommended foundation.

Coverage check: **39 main dossiers (P1–P5) + 5 adjacent (P6) + 13 parked (P7) + 1 PgDog (V4) = 58**, corresponding to 59 source checkouts. All 33 discovery profiles occur in the main/documentary queues; unconfirmed/other-engine pointers are separate. Order is an argued research judgment based on current material; each system's completeness/safety remains limited by its dossier.
