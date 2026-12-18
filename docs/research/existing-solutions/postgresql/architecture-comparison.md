# PostgreSQL consensus architectures: source comparison

English | [Русский](architecture-comparison.ru.md)

**Substantive recheck2026-12-18:** [depth assessment and corrections](architecture-recheck.md), [all 58 dossiers](architecture-recheck-matrix.md). Useful selected architecture paths; full lifecycle and all available source are not uniformly closed.

Updated 2026-12-18 after the deep source pass. 59 pinned source checkouts / 58 bilingual dossier directories; 39 now have paired deep architecture analyses, 19 have bounded exclusion/availability results. This does not mean39 working Raft engines or complete safety audits. [Coverage and next work](deep-coverage.md), [root integration problems](integration-problems.md), [executed checks](deep-tests.md), [independent reviews](independent-review.md), [private implementation boundaries](closed-implementation-boundaries.md).

## Comparison basis

Use the supplied extended Raft paper, Figure 2/3 and §§5–8 ([local PDF](../../../../raft.pdf), SHA-256 `5a5c679b6a7c88007faeff8c3eef19a77e9e5caa8bd7390922584fe8ecf0ce1f`). It is not an RFC. Properties apply to the replicated object. Neon/PolarDB are Paxos-derived analogues and Multigres has its own protocol. Exact commits, dependency contracts, actual build/runtime wiring, errors/restart and Q1–Q20 are in the linked dossiers. A linked library or successful local callback alone is insufficient evidence of an end-to-end guarantee.

## Log arrangements and their actual obligations

```mermaid
flowchart TD
  A[Physical WAL bytes] --> B[Consensus ledger / term / index]
  B --> C[Committed WAL materialization]
  C --> D[PG recovery and publication]
  E[Native WAL or PartWAL] --> F[Consensus descriptors and matching data evidence]
  F --> D
  G[Command or transaction verdict] --> H[Consensus log]
  H --> I[PG execution or prepared participant finish]
  J[Primary lease / rules / routing] --> K[Control consensus]
  K --> L[Native SyncRep / eligibility / fencing / rejoin]
  M[Raft storage API] --> N[PG transaction and local WAL]
```

| Arrangement | Inspected examples | What success must certify | Main additional boundary |
|---|---|---|---|
| WAL payload ledger | [dirac](dirac-pg-raft/architecture-analysis.md) | Durable matching ledger prefix in the selected sync mode | Derived WAL, speculative PG pages, physical restore, publication |
| WAL/PartWAL plus descriptors | [ShardPG](shardpg/architecture-analysis.md), [PolarDB X-Paxos](polardb-x-paxos/architecture-analysis.md) | Descriptor and matching flushed physical bytes/history | Multi-store restart, native core gates, baseline and configuration |
| Raw WAL acceptors plus history | [Neon](neon-safekeepers/architecture-analysis.md), limited [Quan](quan-postgres-db/architecture-analysis.md) | Accepted/flushed WAL under the actual history/election protocol | Acceptor truncation differs from compute/PG heap repair |
| Commands before PG execution | [ProtectDB](protectdb/architecture-analysis.md) | Committed command followed by recoverable deterministic effect | Missing pinned ledger implementation; SQL effect/progress/dedup and complete snapshots |
| Transaction decisions plus participant WAL | [Orochi](orochi-db/architecture-analysis.md); documented [PGD](closed-implementation-boundaries.md) | Durable verdict and recoverable participant outcomes | Orochi worker/backend disconnect/fail-open; PGD closed implementation unavailable |
| HA control plus native WAL | [pgbattery](pgbattery/architecture-analysis.md), [pg-ha](seraphico-pg-ha/architecture-analysis.md), [Patroni](patroni-raft/architecture-analysis.md), [pg-agent](pg-agent-rs/architecture-analysis.md), [ClusterGuard](clusterguard-ha/architecture-analysis.md), [Stolon](stolon/architecture-analysis.md) | Native ACK plus candidate eligibility and enforceable exclusive authority | Control quorum alone does not certify data, sessions or a fresh SQL view |
| Routing/catalog control | [Shahrah](shahrah/architecture-analysis.md), [Geryon](geryon/architecture-analysis.md), [DB Branch](db-branch/architecture-analysis.md) | Recoverable control effect, not arbitrary SQL commit | Routing/data reconciliation and external side effects |
| PG-backed Raft adapter | [pg_broker](pg-broker/architecture-analysis.md), [Artur](raft-with-postgres-as-store/architecture-analysis.md), [libraft](libraft-postgresql/architecture-analysis.md) | Native SQL transaction fulfills the storage callback contract | Network/FSM/install still required; not consensus over all PG WAL |
| Custom authority/rule protocols | [Multigres](multigres/architecture-analysis.md), [Gorgona](gorgona/architecture-analysis.md), [Hanzo](hanzo-sqlha/architecture-analysis.md) | Their own promise/CAS/policy contracts | Cannot import Figure 2 safety by naming them Raft |

## Findings that changed the earlier briefing

| Earlier ambiguity | Deep-pass result and practical implication |
|---|---|
| Missing commit barrier alone prevents PG integration | Normal SyncRep precedes primary ProcArray removal. Cancellation, recovery and independent standby replay are separate escape paths. [Real PG17.6 evidence](experiments/native-syncrep-boundaries.md). Decide acknowledged durability versus linearizable publication explicitly. |
| A Raft dependency means an active integration | PgVisor uses HTTP elections; Orochi worker-local state is inaccessible to ordinary backend submit/RPC paths; antioff SQL bridge and Aloha runtime are disconnected. Inspect executable paths, not only dependencies. |
| Persistence API implies stable ACK | PolarDB term/vote metadata lacks fsync, while detected write failures abort. Geryon vote reset is reproduced. PySyncObj0.3.8 finding is specifically the permitted floor, not every Patroni installation. |
| Retrying Ready repairs a persistence error | Actual etcd3.6.0 test shows no same-Ready redelivery before Advance. The path stalls; a comment is not its retry mechanism. |
| All control leaders preserve the data quorum | Patroni has an explicit transition resolver; pg-ha and pgbattery have sync-policy stages. Reachable maximum in pg-agent is not a general ANY1 intersection proof for arbitrary topology. |
| Snapshot means the database is recoverable | Neon stages acceptor state; ShardPG has baseline replay/checkpoint/admission. Control snapshots omit PGDATA intentionally; VALKV compacted memory FSM and pgraft KV handoff require separate recovery. |
| A fence flag proves the old PG stopped | ClusterGuard traces actual fence→verify→authorize→promote, under agent-enforcement assumptions. PgVisor/Gorgona stop-error paths can still label the node fenced. |
| Any receiver counterexample proves SQL loss | Quan and dreamoutbox examples were narrowed to distinguish reachable sender schedules from synthetic receiver input. No full SQL-loss experiment is claimed there. |
| Proxy retry preserves client semantics | pgbattery distinguishes idle migration/unknown in-flight outcomes. PgVisor can retry a write after losing its reply; durable dedup/outcome lookup is separate. |

These are scoped source/experiment conclusions, not a reliability ranking. [All12 root problems](integration-problems.md) provide the causal boundary, real mechanisms, costs and discriminating experiment for each.

## Applying this to PGiraffe

Q1–Q10 choose a representation to investigate; they do not prove prefix identity, durability or current-term certification. Compare payload ledger, native WAL+metadata, command, decision and HA-control alternatives under the same guarantee. In particular:

- Q6/Q20: certify inherited history before opening SQL, avoiding a promotion/certification circular dependency.
- Q9/Q11–Q15: bind physical state, retained WAL, configuration and durable local voting identity; prove repair/install completion before admission.
- Q16–Q19: separate dirty pages, local commit, publication, read authority and client reply. A control ReadIndex does not refresh an existing SQL snapshot or hide speculative effects/dependent writes.

Every deep dossier answers Q1–Q20 individually. Per-project unresolved lifecycle/fault tests are retained in [coverage](deep-coverage.md); the [test ledger](deep-tests.md) distinguishes real PG, actual library, unit/mock and source-only evidence. Full power-loss, patched-PG and whole-host-pause proofs remain incomplete. No commit/push or user-service deployment was performed.
