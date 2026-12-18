# Architecture corpus quality recheck

Subsequent [substantive quality recheck and corrections](architecture-recheck.md).

**Historical recheck before the deep pass.** Current deep results and changed conclusions: [checkpoint](research-progress.md), [comparison](architecture-comparison.md). Statuses below describe the earlier stage.

English | [Русский](quality-review.ru.md)

**2026-12-17. Finding: a useful architecture atlas and first source pass, not an exhaustive set of deep dossiers.** Log topology and architectural distinctions are covered better than recovery, membership transitions and complete SQL integration. The corpus supports research prioritization; it is not sufficient alone to select a safe implementation architecture.

## Review scope

Read all 58 English dossiers; checked Russian pairs and external source-link correspondence. Cross-checked the comparison, 59-checkout registry and Raft Figure 2, §§5.4, 6–8 requirements. Re-read selected critical paths for 12 dossiers: dirac, ShardPG, ProtectDB, antioff, pg_broker, libraft, pgbattery, PgFacade, Orochi, Geryon, Neon and PolarDB. Fetched five pinned source files from official PG16 and Neon's exact PG16 dependency; neither dependency was cloned in full.

This is a corpus-wide document review with targeted source verification of consequential claims. **Not every source file in all 59 projects was re-read; no new internet completeness census was performed.** Russian pairs received structural and changed-passage semantic checks, not a full literary translation audit. Closed BiHA/PGD/HighGo/Parallel-RAFT implementations remain public-document boundaries, not source-verified internals.

## Technical coverage

| Area | Corpus assessment | Missing for a complete dossier |
| --- | --- | --- |
| Consensus object and logs | Strong distinction between WAL bytes, descriptors, SQL commands, decisions, control metadata and PG storage adapters. | For position logs, establish exactly which bytes/history every counted ACK certifies. |
| Actual build/call wiring | Useful stub/dead-code/fork checks; antioff corrected. | Complete callback/worker/process paths in Orochi, pgControlPlane and pgraft families. |
| Stable term/vote/log | Concrete file/SQL/redb mechanisms and error findings. | Full restart, corruption, power loss and all callback errors; external libraries unaudited. |
| Election, matching, commit/apply | Specific Figure 2 rules and counterexamples. | Library internals mostly delegated; asynchronous races and all roles not covered. |
| Native PostgreSQL integration | Architecture classes established; SyncRep/flush traces added. | Complete chain through recovery/MVCC/SQL for every serious candidate. |
| Snapshots, compaction, bootstrap | Good distinction between control snapshots, log snapshots and PGDATA. | Atomic data+index+term+config install, crash windows, retention and admission. |
| Membership | Voters, data replicas and sync participants distinguished; selected transitions traced. | Complete failure/rollback transitions in Patroni, pg-ha, pgbattery and ShardPG; separate learner catch-up. |
| Fencing, promotion, rejoin | Concrete stop/promote/rewind calls and partial ordering. | Unreachable old primary, host/worker pause, direct clients, stop failure and partially executed action recovery. |
| Reads and clients | Control barrier versus SQL distinguished; useful pgbattery session trace. | SQL snapshot/authority contracts, unknown COMMIT, durable dedup and concrete driver behavior elsewhere. |
| Experiments | Actual checks from three projects retained. | No end-to-end SQL failover/power-loss/snapshot/membership evidence. |

The brief format is mostly effective. However repeated `Q4/Q8–Q10/Q13–Q17` ranges express thematic relevance, **not answers to each question**. Missing SQL ReadIndex in a routing or telemetry project is a scope boundary, not a defect. Complex candidates need a separate detailed trace with a concise README conclusion; exclusions do not need inflated engine audits.

## Consequential corrections in this pass

1. **Physical changes and MVCC were conflated.** Normal synchronous primary COMMIT waits before ProcArray removal; visibility to other sessions during that wait cannot be assumed. Cancellation/settings, restart and standby replay are separate. Corrected six dossier pairs and the comparison. [Native PG trace and integration matrix](pg-integration-boundaries.md).
2. **Antioff:** established disconnected commit-to-SQL path: Go does not call enqueue, worker does not drain apply queue, direct SQL bridge is absent from `OBJS`. Corrected the SQL function name; the comparison no longer presents this fork as operational command replication. [Dossier](antioff-pgraft/README.md).
3. **Neon:** traced quorum `commitLsn` → `ProcessStandbyReply` → `SyncRepReleaseWaiters`, synthetic standby configuration and ProcArray ordering in the exact PG16 gitlink. This closes part of the native commit-hook gap; recovery/read limits remain. [Dossier](neon-safekeepers/README.md).
4. **PolarDB:** traced normal follower bytes/descriptor path: walreceiver fsync → published flush LSN → descriptor physical check → consensus-log flush → append response. Cache/mock/duplicate/leader variants still require a complete proof. [Dossier](polardb-x-paxos/README.md).
5. **Pgbattery:** distinguished initial write opening from already-writable fast path, where independent fence task/gateway checks matter. This is not a reproduced fencing bypass. [Dossier](pgbattery/README.md).

No new clusters or fault tests were run in this pass; corrections follow source re-reading. Previous tests have not been generalized into new guarantees.

## Per-dossier completeness

**P** — architecture and selected paths established; full lifecycle/safety proof incomplete. **L** — limited specimen/fork/dependency/wiring review, insufficient as a full integration dossier. **B** — adequate for the established source/relevance boundary; a full PG Raft implementation is unavailable or absent within that scope. Letters assess research depth, not product quality. A short B exclusion does not need a deep audit of an unrelated engine.

Distribution: **28 P, 11 L, 19 B**. These are review categories, not counts of safe or working engines.

| Dossier | Depth | Main gap or established boundary |
| --- | --- | --- |
| [dirac-pg-raft](dirac-pg-raft/README.md) | P | Flush settings, page repair, interrupted install |
| [shardpg](shardpg/README.md) | P | Physical ACK evidence, prepared outcomes, projection recovery |
| [quan-postgres-db](quan-postgres-db/README.md) | P | Rust prototype limits established; Go line not reviewed |
| [protectdb](protectdb/README.md) | P | Effect/ledger atomicity and deterministic SQL; no DB snapshots |
| [masahiko-sawada-pg-raft](masahiko-sawada-pg-raft/README.md) | L | Unfinished append/apply, durable-before-response chain |
| [pgelephant-pgraft](pgelephant-pgraft/README.md) | P | C apply completion/restart and state-complete snapshots |
| [pg-broker](pg-broker/README.md) | P | Adapter contracts traced; running Raft/FSM/install missing |
| [raft-with-postgres-as-store](raft-with-postgres-as-store/README.md) | P | Storage violations clear; no complete snapshot/recovery |
| [libraft-postgresql](libraft-postgresql/README.md) | P | Commit-index flaw, log ordering and apply/cache recovery |
| [raft-postgres-wrapper](raft-postgres-wrapper/README.md) | P | Volatile state and leader-only DAO; no replicated PG FSM |
| [hyperiondb](hyperiondb/README.md) | P | Data-history eligibility, existing-session fencing, watchdog |
| [dreamoutbox-pg-raft](dreamoutbox-pg-raft/README.md) | P | Core counterexamples reproduced; PG failure path untested |
| [pgbattery](pgbattery/README.md) | P | Full sync-set/fence/gateway/lease proof and PG-redb restart |
| [seraphico-pg-ha](seraphico-pg-ha/README.md) | P | Quorum transition machine and multi-file install recovery |
| [pgvisor](pgvisor/README.md) | L | Active HTTP election differs from unconnected Raft components |
| [pg-agent-rs](pg-agent-rs/README.md) | P | Data eligibility, intended ANY 1 topology and stop confirmation |
| [patroni-raft](patroni-raft/README.md) | P | Complete quorum transition machine and pinned PySyncObj internals |
| [stolon](stolon/README.md) | P | Sync-set transition, keeper/direct-access fencing |
| [vontikov-pgcluster](vontikov-pgcluster/README.md) | P | External authority loss, data eligibility and repair |
| [pgdog](pgdog/README.md) | B | Private EE protocol unavailable; chart is deployment evidence |
| [shahrah](shahrah/README.md) | P | Metadata durability and routing-versus-SQL atomicity |
| [valkv-pgcluster](valkv-pgcluster/README.md) | P | Compacted FSM restart, promote/publication and agent fence |
| [pgfacade](pgfacade/README.md) | P | Stable protocol state, complete-prefix apply, orchestration recovery |
| [sql-raft](sql-raft/README.md) | P | Role events mapped; data admission and divergence repair absent |
| [geryon](geryon/README.md) | P | Proposal/commit distinction, stable vote and apply-error policy |
| [clusterguard-ha](clusterguard-ha/README.md) | P | Automatic failover and restart of partially executed plans |
| [orochi-db](orochi-db/README.md) | P | Worker/backend wiring, fail-open decisions and 2PC recovery |
| [pgelephant-ram](pgelephant-ram/README.md) | L | Bundled engine/daemon authority and data/fence coupling |
| [antioff-pgraft](antioff-pgraft/README.md) | L | Missing commit-to-SQL bridge established in this recheck |
| [metatroni](metatroni/README.md) | L | Only bounded fork delta; full PG safety differences pending |
| [negroni](negroni/README.md) | B | Empty Raft feature; external-DCS HA is a different study |
| [pg-control-plane](pg-control-plane/README.md) | L | Resolve executable/internal versus prototype reconciler |
| [rale](rale/README.md) | B | Standalone coordination library; no PG adapter established |
| [orioledb](orioledb/README.md) | B | Storage substrate; no consensus engine in pinned tree |
| [omnigres](omnigres/README.md) | B | No identified public buildable Raft module |
| [pgex](pgex/README.md) | B | Placeholder, no implementation to audit |
| [alohadb](alohadb/README.md) | L | Core prototype is unwired; no operational commit path |
| [pg-ha-orchestrator](pg-ha-orchestrator/README.md) | B | Integer-FSM educational Raft; PG integration planned |
| [multigres](multigres/README.md) | P | Own rule/promise protocol; full transaction/policy recovery |
| [cabinet](cabinet/README.md) | B | Weighted benchmark; own protocol proof outside PG Raft |
| [cyanpandas-shardpg](cyanpandas-shardpg/README.md) | B | PartWAL precursor; missing exact gitlink remotes |
| [dcdr](dcdr/README.md) | B | Concrete FSM uses SQLite, not PostgreSQL |
| [lapidus](lapidus/README.md) | B | CDC consumer, not consensus |
| [gorgona](gorgona/README.md) | L | Custom GFM protocol; exclusive authority/durability unproved |
| [hanzo-sqlha](hanzo-sqlha/README.md) | L | External Quasar dependency and full native PG lifecycle |
| [diplomat](diplomat/README.md) | B | Consul HTTP client, not PG consensus adapter |
| [pg-leader](pg-leader/README.md) | L | Election-only volatile prototype, no PG promotion |
| [db-branch](db-branch/README.md) | P | Catalog effects versus actual base-image reconciliation |
| [turbodb](turbodb/README.md) | B | Ordinary PG client/ORM path |
| [sraft](sraft/README.md) | B | Firmware consensus; PostgreSQL only telemetry sink |
| [vec-h](vec-h/README.md) | B | GPU RAFT name collision |
| [cauchy](cauchy/README.md) | B | CRDT, no Raft/PG adapter established |
| [neon-safekeepers](neon-safekeepers/README.md) | P | Native feedback traced; recovery/read/membership proof remains |
| [polardb-x-paxos](polardb-x-paxos/README.md) | P | Normal byte/descriptor path traced; special modes/restart remain |
| [hyperiondb-fork](hyperiondb-fork/README.md) | L | Shared store established; full supervisor delta pending |
| [canonical-watcher](canonical-watcher/README.md) | B | Witness packaging; exact packaged Patroni version pending |
| [raftlab-nestjs](raftlab-nestjs/README.md) | B | Name-only match; ordinary CRUD |
| [mha4rdb](mha4rdb/README.md) | B | Design-only; delegated Vastbase implementation unavailable |

Machine-readable register: [quality-review.json](quality-review.json). `targeted_source_recheck` explicitly identifies source rereads in this pass; its absence does not erase the previous source review.

## Next research priorities

1. **Complete physical-WAL reference traces:** dirac, Neon, PolarDB and ShardPG. For each, connect exact payload/positions, positive ACK, persistence errors, restart, replay/publication, new term and repair. Deliver a connected lifecycle, not a list of symbols.
2. **Data preservation across authority changes:** Patroni, pg-ha, pgbattery and Multigres. Trace the entire sync-set/rule transition and candidate admission machine; establish intersection between data holders and eligible selections through member/leader removal and addition.
3. **Command alternative and 2PC:** ProtectDB and Orochi. Verify atomic effect/applied progress, redelivery, prepared outcomes and state-complete bootstrap. Resolve actual wiring first; a SQL helper alone is not a replication architecture.
4. **Discriminating experiments:** snapshot/install crash, lost commit reply, cancellation/relaxed settings, checkpoint before quorum, whole-host pause, majority loss and old-primary return. Specify the expected history and observable SQL outcome before each experiment.

A complete dossier needs scope/build; payload and durable stores; exact normal ACK chain; failure/restart; election/current-term/matching/apply; native PG integration; snapshot/membership; fencing/client/read contract; reproducible checks. Delegation to a library is acceptable with an exact version and adapter contract, explicitly identifying unverified properties.

SHA/range/local-link/bilingual checks establish reproducibility, not claim truth or implementation correctness. Recheck results are recorded in [quality-review-checks.json](quality-review-checks.json). No commit or push was performed.
