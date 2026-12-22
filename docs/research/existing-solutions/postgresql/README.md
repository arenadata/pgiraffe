# Raft for PostgreSQL: existing solutions inventory

English | [Русский](README.ru.md)

**Study queue:** [prioritized projects, segments and reading goals](study-priorities.md).

**Questions for each implementation:** [six architectural questions](analysis-questions.md).

**Nine project dossiers:** Start with the client experience, then trace the mechanism and its limits.
Each project index also links to the deployment guide, design takeaways and original study.
The [study queue](study-priorities.md) sets the research priorities. The table groups projects by comparison goal.

| Project | Question for PGiraffe | Short answers | Checks and plans |
| --- | --- | --- | --- |
| [dirac/pg-raft](dirac-pg-raft/README.md) | [What happens to open sessions when the proxy switches primary?](dirac-pg-raft/user-experience.md) | [WAL operation ledger](dirac-pg-raft/analysis-brief.md) | [Flush, recovery and failover](dirac-pg-raft/experiments.md) |
| [Neon](neon-safekeepers/README.md) | [What survives compute replacement?](neon-safekeepers/user-experience.md) | [WAL consensus](neon-safekeepers/analysis-brief.md) | [Safekeepers](neon-safekeepers/experiments.md) |
| [PolarDB](polardb-x-paxos/README.md) | [When can SQL report success?](polardb-x-paxos/user-experience.md) | [WAL position consensus](polardb-x-paxos/analysis-brief.md) | [X-Paxos](polardb-x-paxos/experiments.md) |
| [BiHA](biha/README.md) | [How does a client reach a writable leader?](biha/user-experience.md) | [Documented election and replication rules](biha/analysis-brief.md) | [Vendor behavior](biha/experiments.md) |
| [Patroni](patroni-raft/README.md) | [When can clients reconnect after a leadership change?](patroni-raft/user-experience.md) | [Control state and synchronous replication](patroni-raft/analysis-brief.md) | [HA policy](patroni-raft/experiments.md) |
| [pg_auto_failover](pg-auto-failover/README.md) | [When can a promoted node accept writes?](pg-auto-failover/user-experience.md) | [Monitor-based HA](pg-auto-failover/analysis-brief.md) | [Monitor and keepers](pg-auto-failover/experiments.md) |
| [PostgreSQL](postgresql-synchronous-replication/README.md) | [What does a synchronous commit guarantee?](postgresql-synchronous-replication/user-experience.md) | [Native baseline](postgresql-synchronous-replication/analysis-brief.md) | [Synchronous replication](postgresql-synchronous-replication/experiments.md) |
| [pgElephant/pgraft](pgelephant-pgraft/README.md) | [How does a key/value result differ from an SQL commit?](pgelephant-pgraft/user-experience.md) | [Extension state](pgelephant-pgraft/analysis-brief.md) | [Raft adapter](pgelephant-pgraft/experiments.md) |
| [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/README.md) | [Does a worker election change the SQL primary?](masahiko-sawada-pg-raft/user-experience.md) | [Election prototype](masahiko-sawada-pg-raft/analysis-brief.md) | [Worker behavior](masahiko-sawada-pg-raft/experiments.md) |

These nine dossiers extend the [earlier comparison](../consensus-comparison.md).
The inventory counts below describe the original survey. An experiment plan does not establish a result.

**PostgreSQL integration approaches:** [shared classification for project analyses](integration-classification.md).

**Delta review before commit:** [corpus consistency, corrections and review limits](commit-review.md).

**Substantive recheck 2026-12-18:** [depth assessment and corrections](architecture-recheck.md), [all 58 dossiers](architecture-recheck-matrix.md). Useful selected architecture paths; full lifecycle and all available source are not uniformly closed.

**Deep pass 2026-12-18:** [12 root problems](integration-problems.md), [architecture comparison](architecture-comparison.md), [39 deep /19 boundary: coverage](deep-coverage.md), [executed checks](deep-tests.md), [current checkpoint](research-progress.md). Full lifecycle/safety verification is not claimed.

**Quality recheck:** [per-dossier completeness and corrections](quality-review.md); [native PG commit, MVCC, replay and integration points](pg-integration-boundaries.md).

**Reviewed: December 17, 2026. Stage 1 — discovery and technical classification.** Sources: public documentation, source code at specific revisions, and developer publications. This discovery stage ran no builds or tests. Later source-level checks are recorded separately below; implementation correctness has not been independently established.

The inventory contains **33 solution and prototype profiles**, including application wrappers and PostgreSQL used as Raft storage. A second search on 2026-12-17 added 12 projects missed in the first pass. Related copies, plans, insufficiently supported claims, and other algorithms are listed separately. This is neither a count of complete consensus replication implementations for PostgreSQL WAL nor a guarantee of exhaustive internet coverage.

[Methodology, queries, revisions, and search limitations](search-log.md). [Common research outline](../README.md).

**Stage 2 — source research:** 59 pinned checkouts, 58 bilingual dossiers. [Architecture comparison](architecture-comparison.md), [registry, depth and checkpoint](research-progress.md), [revisions](source-manifest.json). Traced call paths, incomplete integrations and private-source boundaries are distinguished; this is not a full safety audit.

## Classes

| Code | Object of consensus |
| --- | --- |
| **W** | Physical WAL or PostgreSQL's distributed storage layer. |
| **T** | Transaction commit decisions; changes may be transferred separately. |
| **C** | Control state: primary, membership, leader lock, configuration, and routing. |
| **K** | A restricted API or the component's own KV state. |
| **E** | Election prototype without complete data replication. |
| **R** | Raft over application commands; PostgreSQL as local storage. |

**Raft over control state does not automatically extend its guarantees to a separate WAL.** Such an HA protocol also depends on synchronous replication, candidate eligibility, fencing, and recovery. Parallel-RAFT, Raft-inspired protocols, and standard Raft are not treated as equivalent.

## Comparison

Public source availability and the commercial model are independent properties. "Commercial model not established" means that paid distribution has not been verified, not that commercial use is prohibited. Licenses apply to the component reviewed.

| No. | Solution / developer | Class | Source / license | Distribution and status |
| --- | --- | --- | --- | --- |
| 1 | [pg-raft / dirac](#1-pg-raft--dirac) | W | Public, MIT | Experimental; no production experience claimed. Commercial model not established. |
| 2 | [PolarDB for PostgreSQL Enterprise / Alibaba Cloud](#2-polardb-for-postgresql-enterprise--alibaba-cloud) | W, Parallel-RAFT | Reviewed storage component not found publicly; license not established | Commercial cloud product; public documentation. |
| 3 | [PGD / EDB](#3-pgd--edb) | T + C | Current Raft source not found publicly; vendor terms | Commercial product; documentation 6.4.0 reviewed. |
| 4 | [BiHA / Postgres Professional](#4-biha--postgres-professional) | C | Closed-source BiHA; exact component license not checked | Commercial Postgres Pro distribution; Enterprise 18 documentation. |
| 5 | [HyperionDB / pg_replica](#5-hyperiondb--pg_replica) | C | Public, AGPL-3.0 | Author claims production use; PGXN labels releases stable. Not independently verified. |
| 6 | [pg_raft / dreamoutbox](#6-postgresql-raft-extension--dreamoutbox) | C | Public; license not established | Implemented PG18 prototype/project; commercial model and production maturity not established. |
| 7 | [pgbattery / electricapp](#7-pgbattery--electricapp) | C | Public, AGPL-3.0 | Alpha according to README; AGPL source and a separate commercial offer documented in LICENSE_COMMERCIAL. |
| 8 | [pg-ha / seraphico](#8-pg-ha--seraphico) | C | Public, Apache-2.0 | Implementation with documented invariants and outstanding work; commercial model not established. |
| 9 | [PgVisor / dreamoutbox](#9-pgvisor--dreamoutbox) | C | Public; license not established | Supervisor/proxy; commercial model and production maturity not established. |
| 10 | [pg-agent-rs / ophymx](#10-pg-agent-rs--ophymx) | C | Public, MIT OR Apache-2.0 | Workspace version 0.10.1; commercial model not established. |
| 11 | [Patroni / contributors](#11-patroni) | C | Public, MIT | Actively developed HA manager; its own Raft DCS is marked deprecated. |
| 12 | [Stolon / Sorint.lab](#12-stolon--sorintlab) | C, external DCS | Public, Apache-2.0 | Historical implementation; reviewed branch ends at a 2023 commit. Current support not established. |
| 13 | [pgcluster / vontikov](#13-pgcluster--vontikov) | C, external DCS | Public, MIT | Archived repository; reviewed commit from 2021. |
| 14 | [PgDog Enterprise / PgDog](#14-pgdog-enterprise) | C + K | CE AGPL-3.0; Helm MIT; EE Raft core not found publicly | Commercial EE; individual Raft features marked experimental in the changelog. |
| 15 | [DB Branch / MaSuCcHI, contributors](#15-db-branch) | C | Public core, Apache-2.0 | GA 1.0 according to README; free core and paid modules. |
| 16 | [pgraft / pgElephant](#16-pgraft--pgelephant) | K + C | Public, MIT | SQL extension 2.0.0; inspected path does not implement arbitrary SQL apply. Commercial model not established. |
| 17 | [pg_raft / Masahiko Sawada](#17-pg_raft--masahiko-sawada) | E | Public; license not established | WIP/experimental; log replication incomplete. |
| 18 | [pg_leader / extio1](#18-pg_leader--extio1) | E, Raft-inspired | Public, MIT | Limited election prototype; commercial model not established. |
| 19 | [RaftWithPostgresAsStore / Artur Marek Nowak](#19-raftwithpostgresasstore) | R | Public; license not established | Educational implementation; snapshots/restore incomplete. |
| 20 | [raft-postgres-wrapper / tarunannapareddy](#20-raft-postgres-wrapper) | R | Public; license not established | Application-level Python prototype, with consensus state in memory. |
| 21 | [HighGo HA / HighGo](#21-highgo-ha--highgo) | C | Raft service source not found publicly; license not established | Vendor HA product; distribution terms and the described Raft component version not established. |
| 22 | [Shahrah / rs-alireza](#22-shahrah--rs-alireza) | C | Public, MIT | PG proxy; production maturity and commercial model not established. |
| 23 | [ProtectDB / ssudarshaniitb](#23-protectdb--ssudarshaniitb) | R, modified PG | Public; license for modifications not established | Research fork with deterministic execution; not vanilla PG. |
| 24 | [ShardPG / pg_partdist](#24-shardpg--pg_partdist) | W + T + C, prototype | Public; project license not established | PG16/Citus, core patches; README explicitly rules out production use. |
| 25 | [pg_broker / justusepostgres](#25-pg_broker--justusepostgres) | K + R, prototype | Public, Apache-2.0 | Experimental OpenRaft storage/apply adapters; the main gateway does not use them. |
| 26 | [libraft / Adjoint, aravindgopall](#26-libraft--adjoint) | R, log storage | Public copy, BSD3 according to Cabal/LICENSE | Historical Haskell library; current support not established. |
| 27 | [pgcluster / VALKV-LABS](#27-pgcluster--valkv-labs) | C | Public, Apache-2.0 | HA manager/proxy with embedded OpenRaft; commercial model and production maturity not established. |
| 28 | [quan-postgres-db / jianshangquan](#28-quan-postgres-db--jianshangquan) | W, prototype | Public; license not established | Raft/S3 experiment alongside a separate Go implementation; Raft log does not survive restart. |
| 29 | [PgFacade / 3ilib0ba](#29-pgfacade--3ilib0ba) | C | Public; license not established | Java/Docker HA project; reviewed commit from 2024. Support not established. |
| 30 | [sql-raft / euforia](#30-sql-raft--euforia) | C, elections/roles | Public; license not established | Historical Go/HashiCorp Raft HA prototype, commit from 2016. |
| 31 | [Geryon / GeryonProxy](#31-geryon--geryonproxy) | C | Public; README claims Apache-2.0, LICENSE not found | Multi-DB proxy/pooler; commercial model and production maturity not established. |
| 32 | [ClusterGuard HA / dgudgh](#32-clusterguard-ha--dgudgh) | C | Public, AGPL-3.0 | README describes PG support from 2.2 and commercial enterprise upgrades; production confirmation concerns MySQL. |
| 33 | [Orochi DB / howlerops](#33-orochi-db--howlerops) | T/C, prototype | Public; README leaves licensing pending | Raft integration selected at build time; stubs used by default. |

## Brief technical profiles

All profiles were reviewed on **2026-12-17**. Status and licenses are listed in the table; exact revisions are also recorded in the [search log](search-log.md#revisions-and-verification-basis).

### 1. pg-raft / dirac

[Source dossier](dirac-pg-raft/README.md).

**Revision:** [c7e4fd01](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). C++, with a custom Raft implementation alongside PG. WAL operations and bytes pass through the consensus log; the ledger combines index/term, operation description, and payload. Materialized WAL files remain separate copies. The main path intercepts WAL through FUSE; another variant uses a PostgreSQL patch and hooks. [Storage](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md), [hooks](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c).

**Relevance:** a direct example of the boundary between Raft commitment and serving WAL to standbys. **Investigate next:** differences between flush-gated and sync-rep-commit modes, recovery, compaction, timelines, and configuration restrictions. The project itself maintains a list of unresolved correctness issues. [WAL sender](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/wal_sender.md), [TODO](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/todo.md).

### 2. PolarDB for PostgreSQL Enterprise / Alibaba Cloud

**Source version:** Enterprise Edition, page updated 2026-10-12. The PostgreSQL engine uses a separate distributed storage layer; data files and redo reside on storage nodes. The vendor explicitly identifies Parallel-RAFT as the protocol for storage replica consistency. This is a Raft-derived storage protocol, not standard AppendEntries over unmodified PG WAL. [PG edition documentation](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise).

**Relevance:** consensus below SQL/compute. **Not established:** consensus entry format, exact relationship to WAL, commit/apply, and the commercial storage recovery protocol. The historical open-source X-Paxos variant of PolarDB cannot supply these details by substitution.

### 3. PGD / EDB

**Documentation 6.4.0 reviewed.** Names: EDB Postgres Distributed / Postgres AI Distributed; BDR is the extension component, not a separate current implementation. Data is transferred through logical replication; Raft also manages groups and write-leader routing. [Architecture 6.1](https://www.enterprisedb.com/docs/pgd/6.1/overview/basic-architecture/).

**Important extension of scope:** in 6.4, Quorum Commit with `commit_decision = raft` records the commit decision through embedded Raft after the required acknowledgments; Raft also participates in resolving unfinished transactions. This agrees on transaction outcomes without necessarily putting the full transaction payload in the Raft log. [Quorum Commit 6.4](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/).

**Relevance:** the boundary between logical replication and an agreed decision. **Investigate next:** Raft log contents, persistence of prepared state, recovery, and commit-scope restrictions. Commercial distribution is confirmed by the [vendor release announcement](https://www.enterprisedb.com/press-releases/edb-releases-pgd-64-quorum-commit-bringing-true-distributed-consistency-mission); current public Raft source was not found.

### 4. BiHA / Postgres Professional

**Enterprise 18 reviewed.** Integrated extension/modifications in Postgres Pro. The documentation describes quorum/term and elections as Raft-based; user data travels through physical streaming replication in sync/async modes. BiHA has its own control state and referee nodes with or without WAL. [Architecture](https://postgrespro.ru/docs/enterprise/18/biha-architecture).

**Relevance:** HA integration close to native PG. **Not established from public material:** the complete internal protocol, mapping of the Raft log to WAL, or a consensus gate before replay. BiHA's closed-source status is also noted in a [public 2025 discussion](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). Synchronous WAL acknowledgment alone is not treated as complete textbook Raft.

### 5. HyperionDB / pg_replica

[Source dossier](hyperiondb/README.md).

**Revision:** [e19a55a1](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77). Rust/pgrx + OpenRaft inside a background worker. The Raft command is a decision about the primary; physical streaming replication carries user WAL. [`Decision` type](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L37), [architecture](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/docs/ARCHITECTURE.md).

**Relevance:** an embedded control plane, synchronous quorum, and former-primary rejoin. **Investigate next:** LSN/timeline rules, the relationship between voting and write acknowledgments, and fencing. PGXN releases and GitHub HEAD are not treated as equivalent: [PGXN 0.6.5](https://pgxn.org/dist/pg_replica/0.6.5/) identifies stable releases but does not validate the current branch.

### 6. postgresql-raft-extension / dreamoutbox

[Source dossier](dreamoutbox-pg-raft/README.md).

**Revision:** [0e0731ea](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). C/PGXS, custom Raft in a PG18 background worker. The replicated `SET_PRIMARY` command authorizes a role change; promotion, upstream, and synchronous standbys are then configured. WAL travels through ordinary streaming replication. [Commands](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_cmd.h), [PG actions](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c).

**Relevance:** compact role-management integration within PG. **Investigate next:** term/vote storage, voting freshness checks, lease/fencing, and recovery. Confirming a primary assignment is not the same as confirming each WAL range.

### 7. pgbattery / electricapp

[Source dossier](pgbattery/README.md).

**Revision:** [d1b5e629](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4). Rust + OpenRaft. Consensus state describes membership, modes, and authority; `raft.db` is separate from PGDATA, and WAL travels through streaming replication. [Commands](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L490), [architecture](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/docs/ARCHITECTURE.md).

**Relevance:** the gateway distinguishes a migratable idle connection from an in-flight request; it returns an error for an uncertain outcome rather than silently retrying SQL. [Failover handler](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348). **Investigate next:** migratable session state, synchronous replica set, candidate freshness, leases, and reads. Claimed TLA+/chaos checks were not repeated by us.

### 8. pg-ha / seraphico

[Source dossier](seraphico-pg-ha/README.md).

**Revision:** [368404b7](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17). Rust/OpenRaft DCS, KV/CAS/TTL leader lock, external HA agent, and TCP proxy. The consensus log is the DCS's own WAL; PG WAL is replicated separately. [State machine](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs), [contract](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/docs/en/invariants.md).

**Relevance:** explicit treatment of role transitions, membership, and quorum synchronous replication. **Investigate next:** composition of the two quorums, restart/rejoin, and timing assumptions in fencing. The documented invariants are the author's contract, not the result of our audit.

### 9. PgVisor / dreamoutbox

[Source dossier](pgvisor/README.md).

**Revision:** [7e335d26](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Rust supervisor and L7 proxy with available OpenRaft components. The active election is HTTP polling; the Raft runtime is not wired into the shipped executables. Declared control entries contain nodes, roles and KV; PG handles SQL/WAL. WAL archiving and basebackup form a separate backup pipeline. [Commands](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/types.rs), [WAL pipeline](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/PGVISOR_WAL.md).

**Relevance:** orchestration, bootstrap, and client routing. **Investigate next:** buffering/retry guarantees, open transactions, and lease fencing. Archiving WAL does not mean committing it through Raft.

### 10. pg-agent-rs / ophymx

[Source dossier](pg-agent-rs/README.md).

**Revision:** [5e5a1d1c](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2). OpenRaft + redb; an agent for PostgreSQL/pgpool-II. Agrees on authority through lease/CAS operations; the Raft leader need not be the PG primary. [Consensus adapter](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L1), [workspace license](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/Cargo.toml#L9).

**Relevance:** an explicit analysis of why a correct lease, without integration into the write path, does not guarantee durability of acknowledged writes. The implementation connects authority to synchronous replication and candidate selection. [Quorum commit](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/docs/quorum-commit.md). **Investigate next:** upstream-switch windows, restart, and transaction acknowledgment conditions.

### 11. Patroni

[Source dossier](patroni-raft/README.md).

**Revision:** [b6d00ee4](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab). HA manager; its embedded Raft DCS uses PySyncObj for control KV state. Other modes use an external DCS, including etcd/Consul; data travels through streaming replication. [Backend code](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py).

**Status:** Patroni 5.0.0 was released on 2026-12-16; its own Raft backend is deprecated in current documentation. [Release](https://www.postgresql.org/about/news/patroni-500-released-3494/), [backend deprecation](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/ENVIRONMENT.rst#L139). **Relevance:** a baseline for comparing an external control plane. **Investigate next:** the specific DCS and sync/quorum mode; guarantees of one mode cannot be transferred to others.

### 12. Stolon / Sorint.lab

[Source dossier](stolon/README.md).

**Revision:** [bcea7a75](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6). Keepers/sentinels/proxy, external etcd/Consul/Kubernetes store, and physical streaming replication. No custom WAL-Raft engine is claimed. [README](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/README.md).

**Relevance:** an alternative separation of orchestration and PG. **Investigate next:** synchronous replication policy and fencing. An old commit does not prove that all forms of support have ended; current support is not established.

### 13. pgcluster / vontikov

[Source dossier](vontikov-pgcluster/README.md).

**Revision:** [86e4b03a](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5). PG and a monitoring agent in a Docker image; external etcd or Stoa for leader election/cluster state. The repository is archived. [README](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/README.md).

**Relevance:** a historical DCS-based approach. **Not established:** a detailed data-path contract or current support. It is not counted as a separate consensus WAL engine.

### 14. PgDog Enterprise

[Source dossier](pgdog/README.md).

**Revisions:** CE [0c361f79](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827), Helm [75bf119b](https://github.com/pgdogdev/helm-ee/tree/75bf119b05bef5407abf866faacc634ec22cb50a). EE uses Raft for its HA control plane, maintenance state, and distributed sequence values. The changelog distinguishes AGPL CE from the Enterprise license; the public MIT Helm chart describes `raft.redb` but does not disclose the consensus core implementation. [EE changelog](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/CHANGELOG-ENTERPRISE.md), [deployment](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/README.md#L57).

**Relevance:** a commercial proxy/control plane and a limited API governed by consensus. **Not established:** Raft library, entry format, or relationship to transactional WAL. The chart's MIT license must not be attributed to EE itself. Experimental markers apply to the features listed in the changelog, not automatically to the entire product.

### 15. DB Branch

[Source dossier](db-branch/README.md).

**Revision:** [227b2b86](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5). Manages PostgreSQL/MySQL branches on ZFS. HashiCorp Raft/raft-boltdb agrees on a registry of bases, branches, nodes, operations, and configuration; this is a metadata plane, not a stream of SQL/WAL. [FSM](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go), [storage](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go).

**Distribution:** Apache-2.0 core and paid modules according to the [README](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/README.md). **Relevance:** membership, snapshots, and administrative operations. **Not established:** HA guarantees for user transactions; managing snapshot replication is not equated with Raft commitment of every PG change.

### 16. pgraft / pgElephant

[Source dossier](pgelephant-pgraft/README.md).

**Revision:** [bc816afe](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54), control version 2.0.0. C/Go bridge to etcd-io/raft, SQL API, and its own KV store. Committed entries are passed to a C apply queue. **The inspected worker has no database connection/transaction and explicitly rejects arbitrary SQL apply**; the presence of `SPI_execute` further down does not make that path functional. [Apply guard](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L86), [worker](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L206).

**Relevance:** embedding Raft and providing KV/API functionality. **Not confirmed:** automatic replication of all SQL transactions or native WAL. Marketing references to "log replication" describe its own consensus log unless another path is established from code.

### 17. pg_raft / Masahiko Sawada

[Source dossier](masahiko-sawada-pg-raft/README.md).

**Revision:** [320d2cb8](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1), SQL version 1.0. Experimental C extension: worker, node/group management, election RPCs over SQL/libpq. The checklist leaves log replication and join/part incomplete. [README and TODO](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md).

**Relevance:** election integration prototype. **Not established:** a complete, robust replication protocol. Log tables and an AppendEntries RPC do not remove this limitation.

### 18. pg_leader / extio1

[Source dossier](pg-leader/README.md).

**Revision:** [14a3e656](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756). C extension with Raft-inspired leader election and a Linux network-namespace test setup. The author explicitly limits its purpose to leader election. [Description](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/README.md).

**Relevance:** communication and reproducing partitions. **Not established:** user-data replication, WAL replication, or a complete Raft log.

### 19. RaftWithPostgresAsStore

[Source dossier](raft-with-postgres-as-store/README.md).

**Revision:** [15c76f2c](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2). Artur Marek Nowak; Go/HashiCorp Raft. Uses GORM to store the log, stable state, and KV FSM in PostgreSQL tables. PG provides local persistence for Raft's own entries. [Setup](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go), [storage/FSM](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go).

**Relevance:** PG as a storage adapter. **Limitation:** snapshot/restore contain unfinished methods. This is not cluster replication of arbitrary PG tables; atomicity of apply and progress tracking requires separate verification.

### 20. raft-postgres-wrapper

[Source dossier](raft-postgres-wrapper/README.md).

**Revision:** [3977d25f](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93). Python/HTTP and a custom Raft-like protocol over CartDAO commands. The DAO executes only on the leader after the prototype’s response-counting condition; followers do not execute that PG action; term/log/staged state is in memory in the inspected code. [Node](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py).

**Relevance:** a minimal illustration of command → consensus → PG. **Limitation:** durable consensus state storage is not established; the prototype cannot be treated as crash-safe PostgreSQL replication.

### 21. HighGo HA / HighGo

**Unversioned source:** the vendor describes its Raft service as a distributed KV database for node state and information; agents manage HGDB processes and report to this service. This is control state, not evidence of Raft replication of user WAL. [Raft service description](https://www.highgo.com/cloudPlatform/product/availability).

A separate HA description identifies DB_HA over streaming replication, sync/async modes, and VIP. **Relevance:** a vendor approach separating control from data transfer. **Not established:** version correspondence between the two descriptions, Raft library, log storage, election guarantees, or distribution terms. The Raft page was read through a search-engine copy because direct access through the tool failed; this does not verify the exact implementation. [HA architecture](https://www.highgo.com/products-solutions/solutions/5).

### 22. Shahrah / rs-alireza

[Source dossier](shahrah/README.md).

**Revision:** [ac057a6c](https://github.com/rs-alireza/shahrah/tree/ac057a6c7bf45395f33e74ff47d61486bd03ddfb). Rust PG proxy for geo-sharding. OpenRaft agrees on `SetTopology` and `KeyMoved`; a custom JSON file holds log/vote/FSM state. SQL executes on PostgreSQL backends; user WAL is not this Raft's payload. [Commands](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/types.rs), [store/apply](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs).

**Relevance:** consistent routing and key relocation. **Investigate next:** JSON-store crash durability, atomicity of routing changes and data migration, and reads through follower proxies. Consensus on topology does not establish consensus on every PG change.

### 23. ProtectDB / ssudarshaniitb

[Source dossier](protectdb/README.md).

**Revision:** [ab4f19d5](https://github.com/ssudarshaniitb/protectdb/tree/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7). Modified PostgreSQL with Aria/BCDB deterministic execution, a C++ gateway, and NuRaft. The Raft log contains requests/SQL batches; the `commit()` callback parses them and queues them for the PG executor. A separate segmented Raft log does not replace PG's internal logging. [Callback](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351), [execution queue](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587), [Raft storage](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_log_store.cxx).

**Relevance:** another integration approach — agree on commands before execution in a modified engine. **Not established:** supported SQL coverage, all sources of determinism, the client acknowledgment boundary, or crash atomicity of apply/progress. A PostgreSQL-license badge in the README does not establish the license of all modifications.

### 24. ShardPG / pg_partdist

[Source dossier](shardpg/README.md).

**Reviewed development line:** [xinrongpeng14-web/shardpg, 4f4e5453](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). PG16 + Citus13.1, `pg_partdist`/`pg_raft` extensions, and mandatory core patches. Custom C Raft: group 0 for control, partition groups for PartWAL; a separate RDL stores descriptors and commit/truncation/snapshot events. [Current overview and limitations](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/README.md), [RDL](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c), [PG/Raft boundary](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c).

**Relevance:** a direct experiment with per-partition WAL, quorum/apply, and 2PC decisions. **Limitation:** the README explicitly reports unresolved defects, including loss or invisibility of acknowledged data. Documents contain historical and reverted designs, including SQL `raft_log`; the exact PartWAL/RDL/SQL-store mapping must be established from current code. Documents reference the [CyanPandas/ShardPG](https://github.com/CyanPandas/ShardPG) development line; its main branch and the reviewed line have different commits and are not treated as equivalent.

### 25. pg_broker / justusepostgres

[Source dossier](pg-broker/README.md).

**Revision:** [ea011262](https://github.com/justusepostgres/pg_broker/tree/ea01126292720fd5376f5f1e67f2547c74613f37). PostgreSQL/pgrx event log with a Kafka gateway. Optional `crates/cluster` stores OpenRaft votes/journal in WAL-logged SQL tables; PG COMMIT confirmation serves as the flush callback. Local application of a committed command atomically updates partition data and the applied marker. [Storage adapter](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs), [application](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs).

**Relevance:** a concrete PG-backed Raft log and the boundary between apply and progress tracking. **Limitation:** the main gateway/default SQL 0.2.0 does not use this path; experimental migrations and an alpha harness do not constitute complete network replication. [Status and missing mechanisms](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/docs/distributed-storage.md). Do not treat it as a complete quorum broker or replication of all PG tables.

### 26. libraft / Adjoint

[Source dossier](libraft-postgresql/README.md).

**Reviewed public copy:** [aravindgopall/libraft, ac6776a1](https://github.com/aravindgopall/libraft/tree/ac6776a17aa87c7f7f2701af99972ff08cc28dea). Adjoint's Haskell Raft library with `Raft.Log.PostgreSQL`: log entries with index/term/payload are stored in a SQL table. PostgreSQL WAL provides local persistence of SQL operations; PG WAL itself is not transmitted through Raft. [Adapter](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs), [BSD3 manifest](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/libraft.cabal).

**Relevance:** a historical PG-as-log-store example missed by searches on project names. **Limitation:** `RaftPersist` is delegated to the enclosing monad — this does not establish that term/vote/FSM state is also stored in PG. The original `adjoint-io/raft` link returns 404; current upstream availability and maintenance are not established.

### 27. pgcluster / VALKV-LABS

[Source dossier](valkv-pgcluster/README.md).

**Revision:** [6941cb70](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Rust HA manager/proxy, stock PG, and `vk-agent`. OpenRaft0.9 + sled agree on `TopologyCommand`: primary, roles, upstream, observed LSNs, and sync-degraded state. Raft log/metadata are stored separately from PostgreSQL WAL. [Commands](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/commands.rs), [sled storage](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs).

**Relevance:** orchestration, proxy, replication, and synchronous replication policy management in one binary. **Investigate next:** freshness/fencing, failover under synchronous quorum degradation, and client/session guarantees. This is a different project from the archived `vontikov/pgcluster`.

### 28. quan-postgres-db / jianshangquan

[Source dossier](quan-postgres-db/README.md).

**Revision:** [f407e6d2](https://github.com/jianshangquan/quan-postgres-db/tree/f407e6d251485ec7462f9e3d471e1ff4a4301ac4), specifically `database-rust/`. The shipped Rust-line compute image is stock PG16 with `archive_command`, alongside safekeeper/pageserver/S3 prototypes; the README’s patched-compute description is not supported by that Dockerfile. A custom simplified Rust Raft replicates `AppendWal`; after commitment, WAL reaches the object store/pageserver. The experiment resembles Neon in component separation but uses a different consensus protocol. [Architecture and limitations](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/README.md), [Raft and apply](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs).

**Relevance:** WAL consensus outside compute. **Critical limitation:** the author explicitly notes the lack of a persistent Raft log across restart; FPI-first replay is limited. **Not established:** the connection between PG COMMIT acknowledgment and quorum, or complete recovery. The more "hardened" Go line does not validate the Raft variant.

### 29. PgFacade / 3ilib0ba

[Source dossier](pgfacade/README.md).

**Revision:** [e1d2e7da](https://github.com/3ilib0ba/PgFacade/tree/e1d2e7da1e37531943eef26e310211985c7bd03d). Java/Quarkus Docker orchestrator, pooler, and WAL archiver. Custom `pgfacade-protocol` Raft agrees on PG instance information, settings, switchover notifications, archive metadata, and load-balancer metadata. User data remains in PG; the archive pipeline is not a Raft user-data log. [FSM](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java).

**Relevance:** combining failover, backup, and proxy functionality. **Investigate next:** durable term/vote/log, fencing, and session state: the inspected `RaftServerOperationsLog` uses an in-memory map; file persistence of control objects alone does not establish crash safety of the entire Raft implementation. [Operations log](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java).

### 30. sql-raft / euforia

[Source dossier](sql-raft/README.md).

**Revision:** [bb4ab091](https://github.com/euforia/sql-raft/tree/bb4ab091b98eaccbfa1677107f1822a6062183ae), 2016-07-20. Go/HashiCorp Raft with `raft.db` through raft-boltdb. Raft role observations invoke PostgreSQL handlers for leader/follower configuration and basebackup; PG support is described as >9.5. [Raft setup](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go), [PG driver](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go).

**Relevance:** historical embedded-Raft orchestration. **Limitation:** FSM `Apply` effectively only writes a log message, and the snapshot is empty; user SQL/WAL is not replicated through it. [FSM](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go). License, current support, and crash/fencing guarantees are not established.

### 31. Geryon / GeryonProxy

[Source dossier](geryon/README.md).

**Revision:** [b789fa81](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Go proxy/pooler for PostgreSQL/MySQL/MSSQL. Custom Raft agrees on pool configurations, proxy users, backend attach/detach, and cache invalidation; a separate `raft.log` stores these entries. PostgreSQL executes SQL independently. [FSM](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/fsm.go), [Raft WAL](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go).

**Relevance:** replication of proxy control state. **Not established:** complete runtime integration, restart/partition guarantees, or the connection between routing and PG fencing. The README claims Apache-2.0, but LICENSE was not found in the reviewed tree; this is a claim, not a verified file license.

### 32. ClusterGuard HA / dgudgh

[Source dossier](clusterguard-ha/README.md).

**Revision:** [0151614b](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c), default branch `codex/2.2-postgresql`. Go/HashiCorp Raft + raft-boltdb: control metadata, writer/endpoint leases, operation locks, and change authorization. The PG adapter handles LSN/timeline, native replication, promotion, and rejoin; WAL payload is not placed in the control log. [Consensus](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go), [PG execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go).

**Distribution:** public AGPL-3.0 source; the README describes PG16.4 support from the 2.2 series and subscription enterprise upgrades. **Relevance:** controlled fencing and write-endpoint ownership. **Investigate next:** the lease-to-PG write path, loss of a controller majority, and operation retries. The README's production confirmation concerns MySQL and is not transferred to PG. [Versions and distribution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/README.md).

### 33. Orochi DB / howlerops

[Source dossier](orochi-db/README.md).

**Revision:** [38f02286](https://github.com/howlerops/orochi-db/tree/38f0228648b344829ce62b0a27286fe1067d66f2). HTAP PG extension, custom C Raft, and transaction-submit/commit interfaces. **Key limitation:** the Makefile selects full integration only with `RAFT_INTEGRATION`; by default, `raft_stubs.c` returns success/leader without actual consensus. [Build selection](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59), [stubs](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_stubs.c), [integration code](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c).

**Relevance:** embedding/transaction-coordination prototype and an example of a mismatch between the README and the default build. **Not confirmed:** functionality of the flagged variant, complete distributed apply, recovery, or Raft transmission of native WAL. Apache-2.0 in the README is left pending a license file; production maturity and commercial model are not established.


## Families and infrastructure copies

- **pgElephant:** [RAM](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/README.md) includes pgraft/ramd/ramctrl; ramd separately configures native synchronous replication. [antioff/pgraft](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go) is a related copy of the same architecture; the nested code has an [MIT license](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/LICENSE). Commit differences matter; conclusions about a specific apply guard are not transferred between copies.
- **HyperionDB/pg_replica:** [armantarkhanian/pg-raft](https://github.com/armantarkhanian/pg-raft) is a fork/distribution of this family, not the WAL-Raft project `dirac/pg-raft`. [Image description](https://hub.docker.com/r/armantarkhanian/pg-raft).
- **Patroni:** [Canonical watcher](https://github.com/canonical/postgresql-watcher-operator) and deployment repositories with Patroni/etcd are packaging/infrastructure, not independent consensus engine implementations. Paid distribution support does not change the object of consensus.
- **Patroni-compatible lines:** [Metatroni](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/README.rst) extends Patroni to MySQL while retaining PG/DCS. [Negroni](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/README.md) implements Patroni interfaces in Rust; etcd3/Kubernetes are actually wired in. The README both lists embedded OpenRaft and assigns it to a future phase; the code has an empty `raft` feature but no Raft backend. [Code check](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs). Do not count it as a completed custom embedded Raft implementation.
- **pgElephant control tools:** [pgControlPlane](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/README.md) describes optional pgraft orchestration; this does not add a separately verified WAL-Raft architecture. [RALE](https://github.com/pgElephant/rale/blob/ca08d06723dd29614f4cf589641339dc35f7af32/README.md) is a standalone coordination/KV library; its inclusion in the suite does not establish another PG replication implementation.

## Candidates, plans, and insufficiently supported claims

| Candidate | Established findings | Evidence missing for classification as a complete solution |
| --- | --- | --- |
| **OrioleDB**, [a9c794eb](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e) | Public storage engine; Apache-2.0 OR PostgreSQL. README describes row-level WAL optimized for Raft. [Source](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/README.md). | This describes architectural suitability, not evidence of a shipped Raft replication engine. A concrete proposal/commit/apply path and implementation branch are needed. |
| **Omnigres**, [4f03ed48](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371) | Public Apache-2.0 project. A native Raft clustering claim appeared in a [discussion](https://www.reddit.com/r/PostgreSQL/comments/1nfi579/). | No supporting component was found in the inspected main code search, branch list, or issues/PR search. A negative result does not prove that closed or unpublished work does not exist. |
| **KingbaseES V9 / Kingbase** | The vendor website contains a [claim of built-in Raft replication](https://www.kingbase.com.cn/explore/tech-blog/%E7%9C%81%E7%BA%A7%E9%87%91%E8%9E%8D%E6%A0%B8%E5%BF%83%E7%B3%BB%E7%BB%9F%EF%BC%9A%E5%88%86%E5%B8%83%E5%BC%8F%E6%95%B0%E6%8D%AE%E5%BA%93%E8%BF%81%E7%A7%BB%E5%85%A8%E9%93%BE%E8%B7%AF%E5%AE%9E%E8%B7%B5/). | Technical specification, exact component, relationship to the PG engine/WAL, and implementation license are not established. Other vendor material says "Raft or Paxos"; classification is preliminary. |
| **pgex / szuwgh**, [c9c82776](https://github.com/szuwgh/pgex/tree/c9c82776194da0b2db028e448f48c1c91734fd0f) | The reviewed tree contains only a README promising distributed PG + Raft. | No implementation code. A search result name does not count as an implemented solution. |
| **AlohaDB**, [8d197508](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115) | PG fork with Raft files and GUCs. The [README](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#names-in-alohadb-21-and-upgrading-from-20x) explicitly states that `replication_mode=raft` and `raft_*` do not yet work: no elections/failover/commit quorum. | GUCs or a comment describing shared-memory state as "persistent state" do not establish complete crash-safe WAL-Raft integration. |
| **pg-ha-orchestrator / evansuslovich**, [dd8e3451](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0) | Custom Go Raft over an integer FSM; the [README](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md) explicitly places all PG integration in future work. | Implementing part of Raft is insufficient for classification as an operational PG integration. |
| **Built-in Raft proposal** | Public proposal dated 2025-04-14 and discussion. [Thread](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). | A discussion is not a native Raft release. The [patch for external timeline selection](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577%40yandex-team.ru) is a separate integration prerequisite, not the entire Raft implementation. |

## Related architectures: not standard Raft for PG

| Solution | Reason for separate classification |
| --- | --- |
| **Neon / Databricks Lakebase** | PG compute and WAL safekeepers; the vendor explicitly describes its quorum as Paxos-based. Relevant to WAL durability, but not Raft. [Source](https://neon.com/blog/turning-off-fpw-for-faster-writes). |
| **PolarDB, historical shared-nothing X-Paxos** | A separate consensus log stores WAL positions; native streaming transfers the payload. This does not substitute for the commercial storage's Parallel-RAFT. [Description](https://raw.githubusercontent.com/csudata/PolarDB-for-PostgreSQL.old/master/doc/polardb/ha_paxos.md). |
| **openGauss DCF / derivatives** | Documentation defines DCF as Paxos-based. Shared lineage does not justify calling all GaussDB/MogDB/Vastbase implementations Raft. [DCF](https://docs.opengauss.org/en/docs/5.0.0/docs/AboutopenGauss/dcf.html). |
| **MogDB DCF** | The introduction mentions Paxos and Raft, but Architecture explicitly describes the algorithm modules as Multi-Paxos-based. The protocol needs clarification against a version/codebase; mentioning Raft is not evidence of a separate Raft distribution. [Documentation 5.0](https://docs.mogdb.io/en/mogdb/v5.0/high-available-dcf/). |
| **Postgres Pro multimaster** | Transaction outcome agreement through Paxos and logical replication. Distinct from BiHA. [Enterprise 18](https://postgrespro.ru/docs/enterprise/18/multimaster?lang=en). |
| **Multigres**, [9d411980](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9) | Apache-2.0, early development according to README; a custom generalized-consensus approach to PG HA. A concrete related project, not a confirmed textbook Raft integration. [Code](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/README.md), [HA description](https://multigres.com/blog/high-availability-from-first-principles). |
| **Cabinet**, [adc4bfea](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e) | MIT, research weighted-consensus algorithm and benchmark framework with PostgreSQL/TPC-C and a Raft baseline. Not complete replication of all PG WAL. [Paper](https://arxiv.org/html/2503.08914v1), [code](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/README.md). |
| **YugabyteDB; CockroachDB; WaterbugDB and derivatives; Egres; OmniKV; memdb; distsql; QRDB** | Own storage engines or SQLite; some reuse the PG SQL layer, others only PG wire/parser components. Detailed analysis belongs to [other databases](../other-databases/README.md); these are not ready-made extensions for native PG WAL. [YugabyteDB](https://github.com/yugabyte/yugabyte-db), [WaterbugDB](https://github.com/eatonphil/waterbugdb), [remaining candidates](search-log.md#solutions-for-the-second-research-track). |

## Discovery-stage priorities (historical)

The current full-corpus queue is in [study priorities](study-priorities.md); the list below preserves the discovery-stage plan.

1. **dirac/pg-raft:** physical WAL, ledger, two waiting modes, replay gate, and recovery.
2. **ShardPG and quan-postgres-db:** direct WAL/PartWAL experiments; reconstruct the current log mapping and verify stated limitations before judging suitability.
3. **PGD 6.4:** Raft commit decisions separate from replication payload; reconciliation and commit scopes.
4. **BiHA and PolarDB Enterprise:** native HA and consensus storage; distinguish verified findings from inaccessible internals.
5. **ProtectDB:** consensus commands before deterministic execution in modified PG.
6. **pg_broker and libraft:** PG-backed Raft logs; apply/progress atomicity and local durability boundaries.
7. **pg-agent-rs, pg-ha, HyperionDB, ClusterGuard HA:** differences in control protocols, fencing, and protection of acknowledged writes.
8. **pgbattery, PgFacade, and proxy projects:** client/session failover and uncertain request outcomes.
9. **pgElephant/pgraft and Orochi:** restricted APIs, build flags/stubs, persistence, and implementation boundaries.

**Public evidence does not establish that we have found a complete, independently verified, general-purpose Raft implementation for vanilla PostgreSQL.** The findings include implementations with different objects of consensus, commercially documented mechanisms, and unfinished prototypes. Current guarantee-specific evidence and remaining work are in the deep-pass links at the top; the discovery list is not a safety finding.

## Application adoption

Use the [warehouse example](warehouse-example.md) to compare new systems and migrations under [question 7](analysis-questions.md). Each dossier identifies supported steps and gaps:

- [PostgreSQL synchronous replication](postgresql-synchronous-replication/adoption.md)
- [Patroni with Raft](patroni-raft/adoption.md)
- [pg_auto_failover](pg-auto-failover/adoption.md)
- [BiHA](biha/adoption.md)
- [Neon Safekeepers](neon-safekeepers/adoption.md)
- [PolarDB X-Paxos](polardb-x-paxos/adoption.md)
- [dirac/pg-raft](dirac-pg-raft/adoption.md)
- [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/adoption.md)
- [pgElephant/pgraft](pgelephant-pgraft/adoption.md)
