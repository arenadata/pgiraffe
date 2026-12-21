# Masahiko Sawada's pg_raft: design takeaways

English | [Русский](design-takeaways.ru.md)

[Dossier](README.md) · [Analysis](architecture-analysis.md) · [Proposed experiments](experiments.md)

Reuse the [backend-to-worker handoff pattern](#1-what-to-reuse) as an integration example. Reject its result and startup semantics as a [data replication design](#2-risks-and-rejections). Use the [comparison baselines](#3-comparison-baselines) for missing data-path guarantees.

## 1. What to reuse

- Use typed request/result messages and a worker latch to separate backend and protocol work. Define queue failure, cancellation and restart behavior before reuse.
- Observe role, term, vote, log receipt, durable append, quorum commitment and apply separately. For PostgreSQL, also observe WAL flush, replay, SQL visibility and the client reply. Each signal needs a definition and a recovery check.
- Turn the [freshness examples](../../masahiko-sawada-pg-raft.md#election-rules-worth-testing) and [acknowledgement cases](experiments.md) into acceptance checks. Use the complete durable last-entry pair, or the retained snapshot boundary, for the log freshness decision.

**Sources:** [Architecture diagram and RPC path](architecture-overview.md#1-process-and-rpc-path); [pgiraffe Raft state mapping](../../../../architecture/raft-state-mapping.md#1-state-from-figure-2).

## 2. Risks and rejections

- Reject a writable-database worker as the only voter. A recovering node must vote before promotion, and the vote must remain local across database replacement. Prove persistence before a positive response; the [missing replacement flag](architecture-analysis.md#state-failures-and-recovery) survives any change to transaction wait settings.
- Reject RPC completion and view filtering as barriers for changes in arbitrary application tables. Establish how quorum progress gates SQL publication and what happens to any rejected WAL suffix. Supply a primary fence and a restart contract that also covers committed-only histories.
- Reject local peer edits as voting changes. Link readiness to a state transfer check and use an agreed configuration transition for voting. Keep membership and data copy independently observable.

**Sources:** [Six detailed answers](architecture-analysis.md#six-analysis-questions); [pgiraffe physical WAL integration choice](../../../../architecture/extension-feasibility.md#6-implementation-choice).

## 3. Comparison baselines

These are separate comparison baselines. Their mechanisms do not describe Sawada's Raft prototype.

| Baseline | Specific mechanism and pgiraffe question |
| --- | --- |
| BiHA, vendor-documented PostgreSQL HA | [Election quorum, operational threshold and synchronous commit threshold](../../biha.md#3-three-different-thresholds) are separate. Ask which gate changes SQL write authority and which acknowledges a particular LSN. |
| Neon, safekeeper consensus | Verified [WAL record durability](../../neon.md#1-wal-and-durability) and [SQL feedback versus page-server progress](../../neon.md#2-sql-and-page-server-progress) separate three progress signals. Ask what local and quorum positions the reply certifies. |
| PolarDB, X-Paxos physical replication | Verified [LSN/timeline entry](../../polardb.md#1-from-wal-to-a-consensus-entry) and [checked follower append](../../polardb.md#2-from-follower-disk-to-committed-wal) bind a consensus entry to a separate physical data path. Ask what durable data the consensus reply implies and test metadata persistence separately. |

These examples inform guarantees. The [pgiraffe replication constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) excludes built-in inter-node PostgreSQL replication.

## 4. Open questions

Which process can vote throughout PostgreSQL startup and recovery? Which disk state proves the last vote and log tail after a crash? Where should SQL publication wait, and how should a former writer recover a divergent database image? Which client outcome can be checked after losing a COMMIT reply? The [experiment plan](experiments.md) tests only the prototype boundaries. It does not answer these design questions.
