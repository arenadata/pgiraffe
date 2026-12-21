# Search log: Raft and PostgreSQL

English | [Русский](search-log.ru.md)

**Date: 2026-12-17. Stage 1.** Output: [inventory and brief technical profiles](README.md). Goal: discover implementations and identify the object of consensus; auditing each protocol's correctness is the next stage.

## Scope and methodology

- 80 distinct web queries; 5 GitHub repository queries, yielding 110 unique repositories in the combined results. These are indexed candidates, not a count of PostgreSQL/Raft implementations. Relevant projects underwent selective code inspection.
- Searched for extensions, patches, forks, HA agents, supervisors, proxies, commercial products, research prototypes, and historical implementations. Client-protocol compatibility was distinguished from use of the PostgreSQL engine.
- Discovery sources: web searches in English, Russian, and Chinese; GitHub; indexed GitLab/Gitee/Codeberg/Bitbucket pages; PGXN; vendor documentation and blogs; PostgreSQL mailing lists; arXiv and related research repositories. Talks, dissertations, and conference papers were sought through the web index; conference archives were not exhaustively crawled.
- Verification: description → specific Raft command contents → relationship to PG WAL/replication → status/license → pinned commit. The terms raft, log replication, and production-ready were not accepted as proof of replication of all PG WAL.
- After the initial list, separate passes covered commercial products, Chinese vendors, other hosting platforms, academic material, and queries excluding known names. These added PGD Quorum Commit, PolarDB storage, PgDog EE, DB Branch, and HighGo; Cabinet and Multigres were classified as related approaches. The final control queries after HighGo yielded no additional confirmed families.
- The first pass ended at presumed saturation of these search directions. The recheck below found omissions; the initial saturation assessment was not confirmed. Exhaustive coverage of the entire internet, unindexed work, or closed-source development is not claimed.

## GitHub queries

```text
postgres raft fork:false
postgresql raft fork:false
pg_raft fork:false
pgraft fork:false
"postgresql" "consensus" in:description fork:false
```

Up to 100 results were requested per query; every result set was below that limit. This does not guarantee complete GitHub coverage: the index, description, name, and default branch constrain discovery. `fork:false` reduces duplicates; significant known forks were checked separately.

Additional targeted checks:

- Code search for `raft` in Omnigres, Tencent/TBase, and PgDog. Substrings such as `draft` and `aircraft`, and mentions in vendored code, were not counted as implementations.
- Omnigres: inspected a list of 43 branches; separate searches for `raft` in issues and pull requests returned no matches. This was not an audit of every branch's contents.
- OrioleDB: inspected branch names for Raft candidates; `draft-beta13` is unrelated to Raft. A description of optimized WAL was not treated as evidence of complete Raft integration.

## Web search queries

Deduplicated list; order reflects the combined search passes rather than a strict chronological trace. Some queries investigate exclusions and related algorithms.

```text
PostgreSQL Raft consensus commercial database BiHA PGD
PostgreSQL Raft consensus WAL replication extension research
PostgreSQL "raft" "GTM"
PostgreSQL Raft 高可用 共识 数据库
site:postgrespro.ru biha Raft
site:enterprisedb.com/docs/pgd Raft consensus
Omnigres raft clustering omni_raft
"PostgreSQL" "Raft" "commercial"
"PostgreSQL" "Raft" site:gitlab.com
"PostgreSQL" "Raft" site:gitee.com
"TBase" "Raft"
"Postgres-XL" "Raft"
site:postgrespro.ru/docs/enterprise/18/biha-architecture "Raft"
site:docs.omnigres.org raft
site:github.com/omnigres/omnigres raft
"PostgreSQL" "Raft" "Vastbase"
"PostgreSQL" "Raft" "Kingbase"
"PostgreSQL" "Raft" "HighGo"
"PostgreSQL" "Raft" "TDSQL"
"PostgreSQL" "Raft" "AntDB"
"PostgreSQL" "raft" "Fujitsu"
"PostgreSQL" "raft" "commercial" -site:reddit.com -site:github.com -site:youtube.com
"PostgreSQL" "raft" "OrioleDB"
"PostgreSQL" "Raft" "Omnigres"
site:db-branch.com raft postgres architecture
"Cabinet" "PostgreSQL" "github" Raft
"PostgreSQL" "raft" "replication" -"pgraft" -"patroni" -"yugabyte" -"cockroach" -"pg_raft" -"pg-raft" -site:reddit.com -site:youtube.com -site:pgelephant.github.io
site:neon.com/blog "Paxos"
site:multigres.com/blog "Raft" "consensus"
site:postgresql.org/message-id "Raft" "replication"
"PostgreSQL" "raft" "thesis"
"PostgreSQL" "raft" "prototype" -site:reddit.com
"PostgreSQL" "raft" "GitLab" -site:reddit.com
"PostgreSQL" "Raft" "Kingbase" site:kingbase.com.cn
"raft" "postgresql" site:highgo.com
"RAFT" "PostgreSQL" site:antdb.net
"Raft" "PostgreSQL" site:doc.vastdata.com.cn
"PostgreSQL" "Raft" "commercial" "EDB"
"raft" "PostgreSQL" site:docs.pgdog.dev
"raft" "postgresql" site:alibabacloud.com/help
"raft" "PostgreSQL" site:fujitsu.com
site:alibabacloud.com/help/en/polardb/polardb-for-postgresql "Parallel-RAFT"
site:help.kingbase.com.cn "raft"
site:docs.pgdog.dev "raft"
site:omnigres.org "raft"
"Raft" "PostgreSQL" site:repmgr.org
"Raft" "PostgreSQL" site:pg-auto-failover.readthedocs.io
"Raft" "PostgreSQL" site:postgresql.org/message-id/ "Built-in"
"raft" "PostgreSQL" site:github.com/pgdogdev/helm-ee
site:gitlab.com "pg_raft"
site:gitee.com "PostgreSQL" "raft" -Paxos
site:codeberg.org postgres raft
site:bitbucket.org "bdr" "raft"
"PostgreSQL" "Raft" "implementation" -site:reddit.com -site:youtube.com -site:postgresql.org -site:github.com -site:pgext.cloud -site:pgelephant.github.io
"PostgreSQL" "Raft" "prototype" conference
"PostgreSQL" "Raft" "consensus" SIGMOD
"PostgreSQL" "Raft" "extension" -pgraft -pg_raft -pgelephant -site:reddit.com
"Raft" "PostgreSQL" "GitHub" "WAL" -dirac -pgraft -pgelephant -yugabyte -cockroach -site:reddit.com
"raft" "Postgres" "consensus" "commercial" -EDB -site:reddit.com
"Postgres" "Raft" "DB Branch"
"PostgreSQL" "raft" "KingbaseES V9"
site:multigres.com raft consensus implemented
site:neon.com "Paxos" safekeepers
site:docs.opengauss.org "DCF" "Paxos"
site:postgrespro.ru/docs/enterprise/18/multimaster "Paxos"
"Postgres" "Raft" "replication" "extension" -site:reddit.com -site:github.com -site:pgelephant.github.io -site:pgext.cloud -site:postgresql.org -site:youtube.com
"PostgreSQL" "raft" "consensus" "commercial" -site:reddit.com -site:github.com -site:enterprisedb.com -site:youtube.com
"PostgreSQL" "Raft" "WAL" site:gitlab.com -openbao -vault -awesome
"PostgreSQL" "Raft" "WAL" site:gitee.com -awesome
site:postgrespro.ru "BiHA" "лиценз"
site:pgdog.dev "Enterprise" "license"
site:github.com/omnigres/omnigres "raft consensus"
"PostgreSQL" "Raft" "pg_raft" "research" -site:reddit.com
瀚高 数据库 Raft 高可用
海量 数据库 Vastbase raft 共识
AntDB PostgreSQL raft 共识
金仓 数据库 raft 日志 复制
site.highgo.com PostgreSQL 瀚高 数据库 高可用 RAFT
"PostgreSQL" "Raft" -site:github.com -site:reddit.com -Patroni -BiHA -pgraft -Hyperion -PolarDB -Cockroach -Yugabyte -Neon -TiDB -etcd
"postgres" "raft" "highgo"
```

## Revisions and verification basis

All rows were checked on 2026-12-17. Dates refer to pinned commits where separately recorded; an em dash means no date is provided here. A commit is not a release and does not validate the current production distribution.

| Repository | Reviewed commit | Commit date | License of reviewed code |
| --- | --- | --- | --- |
| [dirac/pg-raft](https://github.com/dirac/pg-raft) | [c7e4fd01](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef) | 2026-11-25 | MIT |
| [hyperiondb/hyperiondb](https://github.com/hyperiondb/hyperiondb) | [e19a55a1](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77) | 2026-11-28 | AGPL-3.0 |
| [dreamoutbox/postgresql-raft-extension](https://github.com/dreamoutbox/postgresql-raft-extension) | [0e0731ea](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2) | 2026-12-14 | Not established |
| [electricapp/pgbattery](https://github.com/electricapp/pgbattery) | [d1b5e629](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4) | 2026-12-02 | AGPL-3.0 |
| [seraphico/pg-ha](https://github.com/seraphico/pg-ha) | [368404b7](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17) | 2026-12-17 | Apache-2.0 |
| [dreamoutbox/pgvisor](https://github.com/dreamoutbox/pgvisor) | [7e335d26](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5) | 2026-11-29 | Not established |
| [ophymx/pg-agent-rs](https://github.com/ophymx/pg-agent-rs) | [5e5a1d1c](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2) | 2026-12-14 | MIT OR Apache-2.0 (Cargo.toml) |
| [patroni/patroni](https://github.com/patroni/patroni) | [b6d00ee4](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab) | 2026-12-16 | MIT |
| [sorintlab/stolon](https://github.com/sorintlab/stolon) | [bcea7a75](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6) | 2023-09-06 | Apache-2.0 |
| [vontikov/pgcluster](https://github.com/vontikov/pgcluster) | [86e4b03a](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5) | 2021-05-15 | MIT |
| [pgdogdev/pgdog](https://github.com/pgdogdev/pgdog) | [0c361f79](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827) | — | AGPL-3.0 |
| [pgdogdev/helm-ee](https://github.com/pgdogdev/helm-ee) | [75bf119b](https://github.com/pgdogdev/helm-ee/tree/75bf119b05bef5407abf866faacc634ec22cb50a) | — | MIT |
| [db-branch/db-branch](https://github.com/db-branch/db-branch) | [227b2b86](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5) | — | Apache-2.0 |
| [pgElephant/pgraft](https://github.com/pgElephant/pgraft) | [bc816afe](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54) | 2026-09-02 | MIT |
| [MasahikoSawada/pg_raft](https://github.com/MasahikoSawada/pg_raft) | [320d2cb8](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1) | 2023-03-15 | Not established |
| [extio1/pg_leader](https://github.com/extio1/pg_leader) | [14a3e656](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756) | 2023-09-30 | MIT |
| [ArturMarekNowak/RaftWithPostgresAsStore](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore) | [15c76f2c](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2) | 2026-01-06 | Not established |
| [tarunannapareddy/raft-postgres-wrapper](https://github.com/tarunannapareddy/raft-postgres-wrapper) | [3977d25f](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93) | 2024-04-20 | Not established |
| [pgElephant/ram](https://github.com/pgElephant/ram) | [be10315f](https://github.com/pgElephant/ram/tree/be10315f3dd94f5492a26c596787b36d1410c2f6) | 2025-09-28 | MIT |
| [antioff/pgraft](https://github.com/antioff/pgraft) | [5f0f24a5](https://github.com/antioff/pgraft/tree/5f0f24a59399d815e137793f6a1b27564d1d22d2) | 2026-03-20 | MIT (pgraft/LICENSE) |
| [szuwgh/pgex](https://github.com/szuwgh/pgex) | [c9c82776](https://github.com/szuwgh/pgex/tree/c9c82776194da0b2db028e448f48c1c91734fd0f) | 2023-07-11 | Not verified in a file |
| [orioledb/orioledb](https://github.com/orioledb/orioledb) | [a9c794eb](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e) | — | Apache-2.0 OR PostgreSQL (README) |
| [omnigres/omnigres](https://github.com/omnigres/omnigres) | [4f03ed48](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371) | — | Apache-2.0 |
| [multigres/multigres](https://github.com/multigres/multigres) | [9d411980](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9) | — | Apache-2.0 |
| [gengruizhang/cabinet](https://github.com/gengruizhang/cabinet) | [adc4bfea](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e) | — | MIT |

Licenses were checked against public repository metadata and available LICENSE/manifest files; exceptions with an explicit source are noted in the table. An unspecified license establishes neither a commercial distribution model nor a free-software license. Profiles cite the exact files supporting architectural findings. Of the main inventory, only `vontikov/pgcluster` is explicitly marked archived by GitHub; commit age alone does not establish that support has ended.

### Commercial sources

| Product | Evidence reviewed | Evidence boundary |
| --- | --- | --- |
| [BiHA](https://postgrespro.ru/docs/enterprise/18/biha-architecture) | Enterprise 18 documentation; also a [discussion of its closed-source status](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). | Quorum/term, elections, streaming replication; the internal commit/apply path is not disclosed. |
| [PGD](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/) | Versioned 6.4.0 Quorum Commit documentation and architecture 6.1. | `commit_decision=raft` confirmed; payload/log contents and all recovery paths not established. |
| [PolarDB PG Enterprise](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise) | PG-edition page, updated 2026-10-12. | Parallel-RAFT on storage nodes; details of historical X-Paxos or a different PolarDB engine cannot be transferred here. |
| [PgDog EE](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/CHANGELOG-ENTERPRISE.md) | Public EE changelog and separate Helm chart. | Chart/CE availability does not establish Raft core availability or matching licenses. |
| [HighGo HA](https://www.highgo.com/cloudPlatform/product/availability) | A search-engine copy describes Raft KV for node state; separately, [DB_HA](https://www.highgo.com/products-solutions/solutions/5) describes streaming replication. | Direct tool access to the Raft page failed; the exact version and correspondence between the two descriptions are unknown. |

## Duplicates, names, and families

| Names | Classification decision |
| --- | --- |
| HyperionDB, `pg_replica`, `armantarkhanian/pg-raft` | One architectural family. The last repository is a fork/distribution, not `dirac/pg-raft`. |
| PGD, BDR, EDB Postgres Distributed / Postgres AI Distributed | Product/component and names within one family, not separate Raft engines. Versions differ. |
| `pgElephant/pgraft`, RAM, `antioff/pgraft` | Base extension, HA suite, and related copy; behavior at specific commits is not treated as equivalent. |
| `dirac/pg-raft`, `MasahikoSawada/pg_raft`, dreamoutbox `pg_raft` | Similar names, different implementations and objects of consensus. |
| Patroni, Canonical watcher, Patroni Docker/deployment examples | A DCS/HA implementation and its packaging. A deployment is not counted as a new consensus engine. |
| Historical PolarDB PG X-Paxos and commercial Parallel-RAFT storage | Different architectures/distributions, not duplicate instances of one protocol. |

## Exclusions and insufficiently supported candidates

| Candidate / result | Basis |
| --- | --- |
| [OrioleDB](https://github.com/orioledb/orioledb), [Omnigres](https://github.com/omnigres/omnigres) | Retained in the README as plans/unconfirmed mechanisms: no shipped Raft path for the claimed purpose was established. |
| [KingbaseES](https://www.kingbase.com.cn/) | A vendor claim exists; the specific component, PG lineage of the implementation, and protocol specification are not established. |
| [szuwgh/pgex](https://github.com/szuwgh/pgex) | Only a README in the inspected tree; no implementation. |
| [Tencent/TBase](https://github.com/Tencent/TBase), Postgres-XL, AntDB, Vastbase, Fujitsu | This pass found insufficient primary evidence of a specific PG Raft integration. This does not prove its absence. |
| TDSQL Raft | A shared brand does not justify transferring descriptions of the MySQL product line to a PG/TBase product. |
| [OpenBao invalidation RFC](https://openbao.org/community/rfcs/invalidation/) | PostgreSQL-specific invalidation is not implemented according to the RFC; Raft and PostgreSQL storage backends do not constitute Raft replication of PG. |
| [repmgr](https://www.repmgr.org/docs/current/repmgrd-failover.html), [pg_auto_failover](https://pg-auto-failover.readthedocs.io/en/main/architecture.html) | HA/failover alone does not establish Raft. No confirmed Raft component was established from the reviewed sources. |
| [mha4rdb](https://github.com/turtacn/mha4rdb) | Management functionality and references to a consensus backend do not establish its own Raft replication of PG. |
| [raftlab-nestjs-sequelize-pg](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg) and similar application results | An application, SQL ORM, and Raft dependency do not equal native PG integration. Not every educational application in the results was audited. Representative PG-store/command-wrapper examples are included in the main inventory. |
| `kubedb/pg-raft-test-yamls`, Patroni deployment examples | Configurations/test setups, not independent consensus engine implementations. |
| Neon/Lakebase, openGauss DCF, Postgres Pro multimaster | Primary documents identify Paxos; listed in the README as relevant engineering approaches, separately from Raft. |
| Multigres, Cabinet | Concrete related projects: generalized consensus and weighted-consensus research with a PG benchmark. Their object/protocol differs from complete textbook Raft replication of PG WAL. |

## Solutions for the second research track

These results are retained as candidates for the [other databases](../other-databases/README.md) section, without detailed investigation in this pass:

- [YugabyteDB](https://github.com/yugabyte/yugabyte-db): PG SQL layer over its own distributed storage.
- [CockroachDB](https://github.com/cockroachdb/cockroach): its own engine with PG wire.
- [WaterbugDB](https://github.com/eatonphil/waterbugdb), [Egres](https://github.com/manishrjain/egres), [OmniKV](https://github.com/SBALAVIGNESH123/OmniKV), [memdb](https://github.com/voicetel/memdb), [distsql](https://github.com/Otheneus/distsql), [QRDB](https://github.com/automate-the-things/go-qrdb): their own storage or SQLite, SQL/wire/parser integration; not ready-made extensions for physical PostgreSQL WAL. Each implementation's maturity and Raft completeness require separate verification.

## Limitations and remaining gaps

- Discovery depends on public indexing and tool access. GitLab, Gitee, and Bitbucket were inspected through web results and accessible pages; there was no complete API crawl of these platforms. Codeberg restricted access through robots.txt.
- Public historical sources comprise mailing lists, old documentation versions, and historical commits. A complete Wayback crawl and paid publication libraries were not used.
- Code search usually covers the indexed/default branch; selective branch inspection does not prove the absence of work in other branches, private repositories, or local patches.
- Closed-source products were studied through descriptions, not code. Distribution terms, exact licenses, and current support are marked unknown where primary evidence was insufficient.
- Commercial claims about transparent failover, durability, and production readiness do not replace verification of client protocols, fencing, and failure scenarios.
- No builds, installations, execution, benchmarks, or fault injection were performed. Maturity descriptions reflect the sources; no independent certification of correctness was performed.
- Next: architectural analysis of selected implementations — log payload/storage, ACK and commit barriers, replay/visibility, elections/fencing, snapshots/membership, and client retry/deduplication. Priorities are in the README; no empty solution directories were created.

## Coverage recheck — 2026-12-17

**Result:** the main inventory expanded from 21 to **33 profiles**. Additions: Shahrah, ProtectDB, ShardPG/pg_partdist, pg_broker experimental adapters, libraft PG storage, VALKV-LABS/pgcluster, quan-postgres-db, PgFacade, sql-raft, Geryon, ClusterGuard HA, and Orochi. A profile identifies a relevant implementation/prototype, not verified production suitability. Orochi's default-stub build path was separately established.

### What the first pass missed

GitHub searches on names/descriptions do not cover implementations mentioned only in README files. An absent web result does not imply absent code either: the new findings include direct WAL/PartWAL experiments. The first pass's saturation conclusion was premature and cannot serve as evidence of full coverage.

The recheck used **34 web queries, 25 distinct GitHub repository queries, and 8 additional pages**. Combined GitHub results yielded **1373 unique repository names**; this is result-set size, not the number of implementations or code audits. Primary README files/trees/source files were read for 46 selected repositories; material new claims were checked against the files cited below.

### Additional GitHub queries

```text
raft postgres in:readme fork:false
raft postgresql in:name,description fork:true
postgres consensus replication in:description fork:false
pgconsensus OR pg_consensus OR postgres-raft in:name fork:true
raft postgres in:readme fork:false topic:postgresql
raft postgres in:readme fork:false topic:postgres
raft postgresql in:readme fork:false topic:postgresql-extension
postgresql "raft" in:description archived:true
postgres openraft in:readme fork:false
postgres pysyncobj in:readme fork:false
postgres libraft in:readme fork:false
postgres raft in:readme fork:false language:C
postgres raft in:readme fork:false language:C++
postgres raft in:readme fork:false language:Haskell
postgres raft in:readme fork:false archived:true
postgres raft wal in:readme fork:false
postgres "raft" "native" in:description fork:false
postgres hashicorp raft in:readme fork:false
postgresql raft in:readme fork:false language:C
postgresql raft in:readme fork:false language:C++
postgresql raft in:readme fork:false topic:postgresql
postgresql raft in:readme fork:false language:Rust
postgresql raft in:readme fork:false language:Java
postgresql raft in:readme fork:false language:Python
postgresql raft in:readme fork:false language:Go
```

Pagination and boundaries:

- `raft postgres in:readme fork:false topic:postgresql`: pages 1–2, with 18 results on the last page.
- `postgresql raft in:readme fork:false topic:postgresql`: pages 1–2, with 21 on the last page.
- `postgresql raft in:readme fork:false language:Rust`: pages 1–3, with 84 on the last page.
- `postgres raft wal in:readme fork:false`: pages 1–5, with 100 still returned on the last page. This is a **bounded sample**, not an exhausted result set.
- General README queries and Java/Go/Python queries cover the first page, up to 100 results; the results contain many applications, educational systems, and deployment examples. C/C++/Haskell result sets were below the limit.
- README searches improve discovery but do not replace code verification. Even a claim that Raft is implemented and an integration file proved insufficient: Orochi has default stubs, Negroni an empty feature without a backend, and AlohaDB a nonfunctional GUC.

### Additional web queries

```text
"PostgreSQL" "raft" replication -site:reddit.com -site:pgelephant.github.io -site:pgext.cloud -yugabyte -cockroach -Patroni -pgraft -Neon -Hyperion -PolarDB -TiDB
"postgres" "raft" "libraft"
"postgresql" "raft-rs"
"PostgreSQL" "Raft" "Paxos" "DCF"
"PostgreSQL" "Raft" "consensus" -yugabyte -cockroach -site:reddit.com -site:pgelephant.github.io -site:pgext.cloud -site:github.com
"MogDB" "Raft" "DCF"
"PostgreSQL" "raft" "libraft" -yugabyte
"Postgres" "Raft" "extension" "leader" -pgraft -pg_raft -pgelephant -yugabyte -cockroach
"PostgreSQL" "Raft" "HA" "commercial" -PGD -BiHA -yugabyte -cockroach -site:reddit.com -site:pgelephant.github.io
"PostgreSQL" "Raft" "extension" "rust" -pg_replica -Hyperion -pgbattery -pgraft -yugabyte -cockroach
"PostgreSQL" "Raft" "replication" "github" -pgraft -pgelephant -yugabyte -cockroach -Patroni -site:reddit.com
"PostgreSQL" "Raft" "ratis"
"PostgreSQL" "Raft" "pgEdge"
"PostgreSQL" "Raft" "Xenon"
"PostgreSQL" "Raft" "Shahrah"
"PostgreSQL" "Raft" "WAL" "commercial" -yugabyte -cockroach -Patroni -pgraft -Hyperion -PolarDB -TiDB -site:reddit.com
"PostgreSQL" "Raft" "Шардман"
"PostgreSQL" "Raft" "Tantor"
"PostgreSQL" "Raft" "Xata"
"PostgreSQL" "Raft" "Fujitsu"
"PostgreSQL" "Raft" "BCDB"
"PostgreSQL" "Raft" "ProtectDB"
Postgres Raft репликация расширение -yugabyte -cockroach -Patroni -pgraft -site:pgelephant.github.io
PostgreSQL Raft WAL 分区 共识 实现 -TiDB -YugabyteDB -CockroachDB
"PostgreSQL" "Raft" "PgFacade"
"PostgreSQL" "Raft" site:gitlab.com -vault -awesome -patroni
"PostgreSQL" "Raft" site:gitee.com -awesome -TiDB -patroni
"PostgreSQL" "Raft" "database" -site:github.com -site:reddit.com -yugabyte -cockroach -pgraft -Patroni -PolarDB -Neon -TiDB -EDB -pg_replica
"PostgreSQL" "Raft" "sql-raft" -site:github.com
"PostgreSQL" "Raft" "ClusterGuard"
"PostgreSQL" "Raft" "Geryon"
"PostgreSQL" "Raft" "Orochi"
"PostgreSQL" "Raft" "replication" "gitlab" -site:reddit.com -vault -patroni -yugabyte -cockroach
"PostgreSQL" "Raft" "storage" "commercial" -PGD -EDB -PolarDB -yugabyte -cockroach -Patroni -site:reddit.com -site:pgelephant.github.io
```

Checked libraries and aliases, commercial products/forks, Russian and Chinese contexts, GitLab/Gitee, and historical projects. GitLab additionally yielded [Gitaly Raft migration](https://gitlab.com/gitlab-org/gitaly/-/tree/praefect-to-raft-migration-doc): replacing Praefect/PostgreSQL metadata storage for Git replication, not Raft replication of PostgreSQL itself. [GitLab PostgreSQL HA](https://support.gitlab.com/hc/en-us/articles/31517254622364-Diagnosing-Patroni-cluster-failures-on-GitLab-Self-Managed) belongs to the Patroni/Consul family, not a new WAL consensus implementation.

### Newly pinned revisions

| Repository | Commit | Commit date |
| --- | --- | --- |
| [rs-alireza/shahrah](https://github.com/rs-alireza/shahrah) | [ac057a6c](https://github.com/rs-alireza/shahrah/tree/ac057a6c7bf45395f33e74ff47d61486bd03ddfb) | 2026-10-15 |
| [ssudarshaniitb/protectdb](https://github.com/ssudarshaniitb/protectdb) | [ab4f19d5](https://github.com/ssudarshaniitb/protectdb/tree/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7) | 2026-09-14 |
| [xinrongpeng14-web/shardpg](https://github.com/xinrongpeng14-web/shardpg) | [4f4e5453](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa) | 2026-12-09 |
| [justusepostgres/pg_broker](https://github.com/justusepostgres/pg_broker) | [ea011262](https://github.com/justusepostgres/pg_broker/tree/ea01126292720fd5376f5f1e67f2547c74613f37) | 2026-12-13 |
| [aravindgopall/libraft](https://github.com/aravindgopall/libraft) | [ac6776a1](https://github.com/aravindgopall/libraft/tree/ac6776a17aa87c7f7f2701af99972ff08cc28dea) | 2024-03-31 |
| [VALKV-LABS/pgcluster](https://github.com/VALKV-LABS/pgcluster) | [6941cb70](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798) | 2026-11-26 |
| [jianshangquan/quan-postgres-db](https://github.com/jianshangquan/quan-postgres-db) | [f407e6d2](https://github.com/jianshangquan/quan-postgres-db/tree/f407e6d251485ec7462f9e3d471e1ff4a4301ac4) | 2026-10-27 |
| [3ilib0ba/PgFacade](https://github.com/3ilib0ba/PgFacade) | [e1d2e7da](https://github.com/3ilib0ba/PgFacade/tree/e1d2e7da1e37531943eef26e310211985c7bd03d) | 2024-06-08 |
| [euforia/sql-raft](https://github.com/euforia/sql-raft) | [bb4ab091](https://github.com/euforia/sql-raft/tree/bb4ab091b98eaccbfa1677107f1822a6062183ae) | 2016-07-20 |
| [GeryonProxy/geryon](https://github.com/GeryonProxy/geryon) | [b789fa81](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356) | 2026-05-03 |
| [dgudgh/ClusterGuard-HA](https://github.com/dgudgh/ClusterGuard-HA) | [0151614b](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c) | 2026-11-11 |
| [howlerops/orochi-db](https://github.com/howlerops/orochi-db) | [38f02286](https://github.com/howlerops/orochi-db/tree/38f0228648b344829ce62b0a27286fe1067d66f2) | 2026-02-22 |

libraft's BSD3 license was checked in Cabal and LICENSE; ClusterGuard's AGPL-3.0 in LICENSE. The exact license of ProtectDB and ShardPG modifications is not established. Geryon's README claims Apache-2.0, but LICENSE is absent from the inspected tree; Orochi's README itself leaves the license file pending. These claims were not promoted to verified licenses.

Additional families and plans:

| Repository | Commit | Commit date |
| --- | --- | --- |
| [CyanPandas/ShardPG](https://github.com/CyanPandas/ShardPG) | [5cfe861e](https://github.com/CyanPandas/ShardPG/tree/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3) | 2026-06-05 |
| [sealdb/metatroni](https://github.com/sealdb/metatroni) | [46b39a64](https://github.com/sealdb/metatroni/tree/46b39a64a23dff843337632d52b87d3cbc078d88) | 2026-08-14 |
| [jcfdeb/negroni](https://github.com/jcfdeb/negroni) | [24bbeee7](https://github.com/jcfdeb/negroni/tree/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc) | 2026-11-12 |
| [pgElephant/pgControlPlane](https://github.com/pgElephant/pgControlPlane) | [d2fa9e54](https://github.com/pgElephant/pgControlPlane/tree/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7) | 2025-10-24 |
| [pgElephant/rale](https://github.com/pgElephant/rale) | [ca08d067](https://github.com/pgElephant/rale/tree/ca08d06723dd29614f4cf589641339dc35f7af32) | 2025-09-03 |
| [Vern-AllWorks-LLC/alohadb](https://github.com/Vern-AllWorks-LLC/alohadb) | [8d197508](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115) | 2026-12-15 |
| [evansuslovich/pg-ha-orchestrator](https://github.com/evansuslovich/pg-ha-orchestrator) | [dd8e3451](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0) | 2026-10-18 |

ShardPG: `CyanPandas/ShardPG` main and the reviewed later `xinrongpeng14-web/shardpg` line differ; documented properties were not transferred automatically between them. The shared `pgcluster` name likewise does not merge VALKV-LABS and vontikov into one project.

### Additional exclusions and implementation limitations

| Candidate | Verified basis |
| --- | --- |
| Negroni | Patroni-compatible Rust HA; etcd3/Kubernetes implemented, embedded OpenRaft still a feature/plan, not a wired backend. [Source](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/README.md). |
| Metatroni | Patroni derivative with a MySQL extension; not a new independent PG/Raft architecture. [Source](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/README.rst). |
| pgControlPlane / RALE | Suite/orchestration and standalone KV, not two new WAL-Raft engines. [Source](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/README.md). |
| AlohaDB | PG fork with a Raft/GUC skeleton; the README explicitly states that the mode does not work yet. [Source](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1886). |
| pg-ha-orchestrator | Custom educational Raft; all PG integration is planned but has not started. [Source](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md). |
| decodeRing | Secrets store: PostgreSQL backend in single mode, SQLite in Raft mode; not a PG+Raft path. [Source](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/README.md). |
| Lapidus | CDC/logical decoding; the Raft match comes from replication slot name `walts_raft`, not a consensus implementation. [Source](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/README.md). |
| Gorgona/GFM | Custom P2P HA/epoch/quorum-fencing mechanism; no Raft implementation established from the reviewed sources. [Source](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/readme.md). |
| Hanzo SQL | PG fork; the README explicitly describes Quasar consensus and the absence of Raft/Patroni. [Source](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/README.md). |
| Diplomat | Ruby Consul client with a Rails/PostgreSQL configuration example, not a PG HA/replication engine. [Source](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/README.md). |
| TurboDB | PG driver and Redis-native replicated-state adapter are different components, not evidence of PG-Raft. [Source](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/README.md). |
| SRAFT | ESP32 consensus/authentication; PostgreSQL collects experimental metrics. [Source](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/README.md). |
| Vec-H | RAFT refers to a GPU/ANN patch in a benchmark stack, not established PG consensus replication. [Source](https://github.com/mageirakos/vec-h/blob/a6b62a0e502d11301634ae4b22788db75057a442/README.md). |
| CAUCHY | CRDT system; the README contrasts it with Raft/Paxos. [Source](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/README.md). |

For Orochi, the finding is not merely that Raft was not found: its [Makefile](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59) can select integration instead of stubs. The project is therefore included **as an unverified prototype with optional integration**; the default build was not accepted as evidence of consensus guarantees.

The [MogDB DCF](https://docs.mogdb.io/en/mogdb/v5.0/high-available-dcf/) introduction mentions Paxos/Raft, but the algorithm modules are described as Multi-Paxos. This clarification is retained under related architectures without declaring another confirmed Raft distribution.

Additional candidates for the second research track (own engine or PG wire, not native PG WAL):
[vul-os/basin](https://github.com/vul-os/basin/blob/1d5fa7e68a8a817ee1e87ef0385a55c1c4018bdf/README.md), [tamnd/rupg](https://github.com/tamnd/rupg/blob/2d7f17d20309c16a14340d2dcf87d12a92d2f6be/README.md), [angarabase/angarabase](https://github.com/angarabase/angarabase/blob/68ba0cd5fad5a6d4ca87ec1c4ad87d106d26f1c0/README.md), [vijyant145/avgres](https://github.com/vijyant145/avgres/blob/13e640a3b73154ed8ac9e8bae151f02f28bc740e/README.md), [mirkobrombin/go-elephant](https://github.com/mirkobrombin/go-elephant/blob/5fecee63ebbe3343dd52d1235dc4757f8c1135aa/README.md), [falcondb-lab/falcondb](https://github.com/falcondb-lab/falcondb/blob/f4ebe8091ec83f6d705083b675dcafa1eb8f0827/README.md), [poyrazK/cloudSQL](https://github.com/poyrazK/cloudSQL/blob/d9dc734a663cca3a925470269f46d164c8a5f006/README.md), [gentialiaj411/trans-db](https://github.com/gentialiaj411/trans-db/blob/52ad9237396ec22d3e491f0a70738ec2de2a045c/README.md), [alex-dukhno/isomorphicdb](https://github.com/alex-dukhno/isomorphicdb/blob/32e657a9f6ebc8551f7fbaca83292c4b92f44a96/README.md), [zoid-archive/fakegres](https://github.com/zoid-archive/fakegres/blob/03f49b25e87e530e040247c241419ec3b7e19099/README.md), [Pranav2612000/distributed-postgres-POC](https://github.com/Pranav2612000/distributed-postgres-POC/blob/e8c3029b7387df6afde474937d0b780c1fd66761/README.md), [jeckscolari/elefantdb](https://github.com/jeckscolari/elefantdb/blob/3981249a8cf866eb0eeab4a3829f4e10eed74e02/README.md).
The Raft implementation status of each database is not independently established here; some README files describe plans rather than a working protocol.

### What remains open after the recheck

The survey is substantially more complete, but **coverage of all existing solutions has not been demonstrated**. Remaining gaps include unexhausted broad GitHub README result sets, unindexed/closed-source work, some alternate branches, and other hosting platforms without a full API crawl. Applications merely using PG and Raft alongside each other are not exhaustively listed; the inventory focuses on engineering integrations, with PG-store/command-wrapper examples retained as a separate class.

No builds or tests were run. The second search added profiles and refined classification but did not replace a future architectural audit. No new files or empty solution directories were created during that recheck.


## Source-stage follow-up, 2026-12-17

The [source registry](research-progress.md) covers 59 checkouts/58 bilingual dossiers, with exact revisions and review limits. Four previously unpinned references (HyperionDB fork, Canonical watcher, NestJS app, mha4rdb) were resolved to HEAD once and then reviewed at that SHA; original discovery pins were not silently advanced.

Source corrections: Rust-line quan compute is stock PG16/archive_command, not the README's patched-compute path; pg_broker default SQL is 0.2.0; Python wrapper applies DAO only on its leader. PgVisor has OpenRaft components but the active election path is HTTP polling/minimum node ID. Hanzo SQLHA and Gorgona GFM contain real PG HA adapters under custom/external protocols, so their exclusion is specifically from demonstrated **Raft**, not from PG HA altogether. The current ShardPG membership code differs materially from its older no-joint-consensus audit.

These are source-stage findings; see the linked dossiers for code lines, executed tests and unverified failure scenarios. Other-engine/PG-wire-only projects listed for track 2 remain outside this PG-engine pass. A reference to a planned protocol or private engine is not an implemented public adapter.


## Deep source pass — 2026-12-18

The selected registry now has39 paired deep analyses and19 bounded exclusions/availability reviews. [Current coverage](deep-coverage.md), [root integration problems](integration-problems.md), [executed checks and limits](deep-tests.md). This search log preserves discovery history and original links; it is not the latest source-proof matrix. Twelve historical pinned README references outside the checkout registry and one mutable historical raw URL were not revalidated by the final local source checker; see deep-verification.json. They are not safety evidence for the deep conclusions.
