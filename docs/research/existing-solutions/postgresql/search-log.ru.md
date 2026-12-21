# Журнал поиска: Raft и PostgreSQL

[English](search-log.md) | Русский

**Дата: 2026-12-17. Этап 1.** Результат — [реестр и краткие досье](README.ru.md). Цель: обнаружить реализации и определить объект консенсуса; аудит корректности каждого протокола — следующий этап.

## Охват и методика

- 80 различных web-запросов; 5 запросов GitHub repositories, 110 уникальных репозиториев в объединённой выдаче. Это кандидаты по индексу, не число реализаций PostgreSQL/Raft. Код изучался выборочно для релевантных проектов.
- Искались расширения, патчи, форки, HA agents, supervisors, proxies, коммерческие продукты, исследовательские прототипы и исторические реализации. Совместимый клиентский протокол отделён от использования PostgreSQL engine.
- Источники открытия: web-поиск на английском, русском и китайском; GitHub; индексируемые GitLab/Gitee/Codeberg/Bitbucket; PGXN; документация и блоги производителей; PostgreSQL mailing lists; arXiv и связанные исследовательские репозитории. Доклады, диссертации и conference papers искались через web-индекс; отдельный полный обход конференционных архивов не выполнялся.
- Проверка: описание → конкретный объект Raft-команд → связь с PG WAL/replication → status/license → закреплённый commit. Слова raft, log replication и production-ready не принимались за доказательство репликации всего PG WAL.
- После первоначального списка выполнены отдельные проходы по коммерческим продуктам, китайским вендорам, другим хостингам, научным материалам и запросам с исключением известных названий. Они добавили PGD Quorum Commit, PolarDB storage, PgDog EE, DB Branch и HighGo; Cabinet и Multigres вынесены в смежные подходы. Последние контрольные запросы после HighGo новых подтверждённых семейств не дали.
- Первый проход завершили при предполагаемом насыщении перечисленных направлений. Повторная проверка ниже обнаружила пропуски; первоначальная оценка насыщения не подтверждена. Буквальная полнота всего интернета, неиндексируемых и закрытых разработок не утверждается.

## Запросы GitHub

```text
postgres raft fork:false
postgresql raft fork:false
pg_raft fork:false
pgraft fork:false
"postgresql" "consensus" in:description fork:false
```

Запрашивалось до 100 результатов на запрос; каждая выдача была меньше лимита. Это не гарантирует полноту GitHub: индекс, описание, имя и default branch ограничивают обнаружение. `fork:false` уменьшает дубли; значимые известные forks проверялись отдельно.

Дополнительные целевые проверки:

- Code search `raft` в Omnigres, Tencent/TBase и PgDog. Подстроки `draft`, `aircraft` и упоминания в vendored code не считались реализацией.
- Omnigres: просмотрен перечень 43 веток; отдельно искалось `raft` в issues и pull requests — совпадений не получено. Это не аудит содержимого каждой ветки.
- OrioleDB: просмотрены имена веток с проверкой Raft-кандидатов; `draft-beta13` не относится к Raft. Описание оптимизированного WAL не признано доказательством законченной Raft-интеграции.

## Запросы web-поиска

Список без повторов; порядок соответствует объединённым поисковым проходам, а не строгой временной трассе. Часть запросов проверяет исключения и соседние алгоритмы.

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

## Ревизии и основания проверки

Все строки проверены 2026-12-17. Дата — дата закреплённого commit, когда отдельно зафиксирована; «—» означает, что дату здесь не приводим. Commit не равен релизу и не удостоверяет текущую production-поставку.

| Репозиторий | Проверенный commit | Дата commit | Лицензия рассмотренного кода |
| --- | --- | --- | --- |
| [dirac/pg-raft](https://github.com/dirac/pg-raft) | [c7e4fd01](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef) | 2026-11-25 | MIT |
| [hyperiondb/hyperiondb](https://github.com/hyperiondb/hyperiondb) | [e19a55a1](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77) | 2026-11-28 | AGPL-3.0 |
| [dreamoutbox/postgresql-raft-extension](https://github.com/dreamoutbox/postgresql-raft-extension) | [0e0731ea](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2) | 2026-12-14 | Не установлена |
| [electricapp/pgbattery](https://github.com/electricapp/pgbattery) | [d1b5e629](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4) | 2026-12-02 | AGPL-3.0 |
| [seraphico/pg-ha](https://github.com/seraphico/pg-ha) | [368404b7](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17) | 2026-12-17 | Apache-2.0 |
| [dreamoutbox/pgvisor](https://github.com/dreamoutbox/pgvisor) | [7e335d26](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5) | 2026-11-29 | Не установлена |
| [ophymx/pg-agent-rs](https://github.com/ophymx/pg-agent-rs) | [5e5a1d1c](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2) | 2026-12-14 | MIT OR Apache-2.0 (Cargo.toml) |
| [patroni/patroni](https://github.com/patroni/patroni) | [b6d00ee4](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab) | 2026-12-16 | MIT |
| [sorintlab/stolon](https://github.com/sorintlab/stolon) | [bcea7a75](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6) | 2023-09-06 | Apache-2.0 |
| [vontikov/pgcluster](https://github.com/vontikov/pgcluster) | [86e4b03a](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5) | 2021-05-15 | MIT |
| [pgdogdev/pgdog](https://github.com/pgdogdev/pgdog) | [0c361f79](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827) | — | AGPL-3.0 |
| [pgdogdev/helm-ee](https://github.com/pgdogdev/helm-ee) | [75bf119b](https://github.com/pgdogdev/helm-ee/tree/75bf119b05bef5407abf866faacc634ec22cb50a) | — | MIT |
| [db-branch/db-branch](https://github.com/db-branch/db-branch) | [227b2b86](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5) | — | Apache-2.0 |
| [pgElephant/pgraft](https://github.com/pgElephant/pgraft) | [bc816afe](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54) | 2026-09-02 | MIT |
| [MasahikoSawada/pg_raft](https://github.com/MasahikoSawada/pg_raft) | [320d2cb8](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1) | 2023-03-15 | Не установлена |
| [extio1/pg_leader](https://github.com/extio1/pg_leader) | [14a3e656](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756) | 2023-09-30 | MIT |
| [ArturMarekNowak/RaftWithPostgresAsStore](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore) | [15c76f2c](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2) | 2026-01-06 | Не установлена |
| [tarunannapareddy/raft-postgres-wrapper](https://github.com/tarunannapareddy/raft-postgres-wrapper) | [3977d25f](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93) | 2024-04-20 | Не установлена |
| [pgElephant/ram](https://github.com/pgElephant/ram) | [be10315f](https://github.com/pgElephant/ram/tree/be10315f3dd94f5492a26c596787b36d1410c2f6) | 2025-09-28 | MIT |
| [antioff/pgraft](https://github.com/antioff/pgraft) | [5f0f24a5](https://github.com/antioff/pgraft/tree/5f0f24a59399d815e137793f6a1b27564d1d22d2) | 2026-03-20 | MIT (pgraft/LICENSE) |
| [szuwgh/pgex](https://github.com/szuwgh/pgex) | [c9c82776](https://github.com/szuwgh/pgex/tree/c9c82776194da0b2db028e448f48c1c91734fd0f) | 2023-07-11 | Не проверена в файле |
| [orioledb/orioledb](https://github.com/orioledb/orioledb) | [a9c794eb](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e) | — | Apache-2.0 OR PostgreSQL (README) |
| [omnigres/omnigres](https://github.com/omnigres/omnigres) | [4f03ed48](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371) | — | Apache-2.0 |
| [multigres/multigres](https://github.com/multigres/multigres) | [9d411980](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9) | — | Apache-2.0 |
| [gengruizhang/cabinet](https://github.com/gengruizhang/cabinet) | [adc4bfea](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e) | — | MIT |

Лицензии сверялись по публичным метаданным репозитория и доступным LICENSE/manifest; исключения с явным источником отмечены в таблице. Неопределённая лицензия не означает ни коммерческую, ни свободную поставку. Точные файлы, подтверждающие архитектурные выводы, приведены в досье. Только `vontikov/pgcluster` из основного списка прямо отмечен GitHub как archived; возраст commit сам по себе не доказывает прекращение поддержки.

### Коммерческие источники

| Продукт | Что проверено | Граница доказательства |
| --- | --- | --- |
| [BiHA](https://postgrespro.ru/docs/enterprise/18/biha-architecture) | Документация Enterprise 18; дополнительно [обсуждение закрытости](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). | Quorum/term, выборы, streaming replication; внутренний commit/apply path не раскрыт. |
| [PGD](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/) | Версионные документы 6.4.0 Quorum Commit и архитектура 6.1. | `commit_decision=raft` подтверждён; состав payload/log и все recovery-пути не установлены. |
| [PolarDB PG Enterprise](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise) | Страница PG-редакции, обновление 2026-10-12. | Parallel-RAFT у storage nodes; нельзя переносить сюда детали старого X-Paxos или другого PolarDB engine. |
| [PgDog EE](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/CHANGELOG-ENTERPRISE.md) | Публичный EE changelog и отдельный Helm chart. | Доступность chart/CE не означает доступность Raft core или совпадение лицензий. |
| [HighGo HA](https://www.highgo.com/cloudPlatform/product/availability) | Поисковая копия страницы описывает Raft KV для состояния узлов; отдельно [DB_HA](https://www.highgo.com/products-solutions/solutions/5) описывает streaming replication. | Прямое открытие Raft-страницы инструментом не удалось; точная версия и соответствие двух описаний неизвестны. |

## Дубли, имена и семейства

| Имена | Решение об учёте |
| --- | --- |
| HyperionDB, `pg_replica`, `armantarkhanian/pg-raft` | Одно архитектурное семейство. Последний репозиторий — fork/поставка, не `dirac/pg-raft`. |
| PGD, BDR, EDB Postgres Distributed / Postgres AI Distributed | Продукт/компонент и названия одной семьи; не отдельные Raft engines. Версии различаются. |
| `pgElephant/pgraft`, RAM, `antioff/pgraft` | Базовое расширение, HA-suite и родственная копия; поведение конкретных commits не отождествляется. |
| `dirac/pg-raft`, `MasahikoSawada/pg_raft`, dreamoutbox `pg_raft` | Похожие имена, разные реализации и объекты консенсуса. |
| Patroni, Canonical watcher, Patroni Docker/deployment examples | Реализация DCS/HA и её упаковка. Deployment не считается новым consensus engine. |
| PolarDB PG historical X-Paxos и коммерческий Parallel-RAFT storage | Разные архитектуры/поставки, не дубль одного протокола. |

## Исключения и кандидаты без достаточного подтверждения

| Кандидат / результат | Основание |
| --- | --- |
| [OrioleDB](https://github.com/orioledb/orioledb), [Omnigres](https://github.com/omnigres/omnigres) | Сохранены в README как планы/неподтверждённые механизмы: нет установленного поставляемого Raft path для заявленного назначения. |
| [KingbaseES](https://www.kingbase.com.cn/) | Есть заявление вендора; не установлены конкретный компонент, PG-lineage рассматриваемой реализации и спецификация протокола. |
| [szuwgh/pgex](https://github.com/szuwgh/pgex) | В проверенном tree только README, реализации нет. |
| [Tencent/TBase](https://github.com/Tencent/TBase), Postgres-XL, AntDB, Vastbase, Fujitsu | По этому проходу не получено достаточного первичного подтверждения конкретной Raft-интеграции PG. Это не доказательство её отсутствия. |
| TDSQL Raft | Нельзя переносить описание MySQL-линейки на PG/TBase-продукт по общему бренду. |
| [OpenBao invalidation RFC](https://openbao.org/community/rfcs/invalidation/) | PostgreSQL-specific invalidation не реализована согласно RFC; Raft и PostgreSQL storage backends не превращаются в Raft-репликацию PG. |
| [repmgr](https://www.repmgr.org/docs/current/repmgrd-failover.html), [pg_auto_failover](https://pg-auto-failover.readthedocs.io/en/main/architecture.html) | HA/failover сами по себе не доказывают Raft. Подтверждённый Raft-компонент в рассмотренных источниках не установлен. |
| [mha4rdb](https://github.com/turtacn/mha4rdb) | Управление и ссылки на consensus backend не доказывают собственной Raft-репликации PG. |
| [raftlab-nestjs-sequelize-pg](https://github.com/Rishabhdewang/raftlab-nestjs-sequelize-pg) и похожие прикладные результаты | Наличие приложения, SQL ORM и Raft-зависимости не равно интеграции native PG. Не проводился аудит каждого учебного приложения из выдачи. Репрезентативные PG-store/command-wrapper примеры включены в основной реестр. |
| `kubedb/pg-raft-test-yamls`, Patroni deployment examples | Конфигурации/стенды; не независимые реализации consensus engine. |
| Neon/Lakebase, openGauss DCF, Postgres Pro multimaster | Первичные документы называют Paxos; перечислены в README как инженерно близкие, отдельно от Raft. |
| Multigres, Cabinet | Конкретные соседние проекты: generalized consensus и weighted-consensus research с PG benchmark. Объект/протокол отличен от готовой textbook Raft-репликации PG WAL. |

## Решения для второго направления

Эти результаты сохранены как кандидаты для раздела [других БД](../other-databases/README.ru.md), без глубокого исследования в данном проходе:

- [YugabyteDB](https://github.com/yugabyte/yugabyte-db): PG SQL layer поверх собственного распределённого storage.
- [CockroachDB](https://github.com/cockroachdb/cockroach): собственный engine с PG wire.
- [WaterbugDB](https://github.com/eatonphil/waterbugdb), [Egres](https://github.com/manishrjain/egres), [OmniKV](https://github.com/SBALAVIGNESH123/OmniKV), [memdb](https://github.com/voicetel/memdb), [distsql](https://github.com/Otheneus/distsql), [QRDB](https://github.com/automate-the-things/go-qrdb): собственное/SQLite-хранилище, SQL/wire/parser integration; не готовые расширения физического WAL PostgreSQL. Отдельная зрелость и полнота Raft каждой реализации требуют проверки.

## Ограничения и оставшиеся пробелы

- Поиск зависит от публичного индекса и доступности инструментам. GitLab, Gitee, Bitbucket просматривались через web-выдачу и доступные страницы; полного API-обхода этих хостингов не было. Codeberg ограничивал доступ robots.txt.
- Публичные архивные источники — mailing lists, старые версии документации, исторические commits. Полный Wayback-обход и платные библиотеки публикаций не использовались.
- Code search обычно относится к индексируемой/default branch; выборочная проверка веток не доказывает отсутствие разработки в других branches, private repos или локальных патчах.
- Закрытые продукты исследованы по описаниям, не по коду. Условия поставки, точная лицензия и актуальная поддержка отмечены как неизвестные там, где первичных сведений не хватило.
- Коммерческие заявления о прозрачном failover, durability и production readiness не заменяют проверки клиентского протокола, fencing и fault scenarios.
- Сборка, установка, запуск, benchmarks и fault injection не выполнялись. Указанная зрелость — статус источников; собственная сертификация корректности не проводилась.
- Следующий шаг — архитектурный разбор выбранных implementations: log payload/storage, ACK и commit barrier, replay/visibility, elections/fencing, snapshots/membership и client retry/deduplication. Приоритеты приведены в README; пустые solution-каталоги не создавались.

## Повторная проверка полноты — 2026-12-17

**Результат:** основной реестр расширен с 21 до **33 карточек**. Добавлены Shahrah, ProtectDB, ShardPG/pg_partdist, pg_broker experimental adapters, libraft PG storage, VALKV-LABS/pgcluster, quan-postgres-db, PgFacade, sql-raft, Geryon, ClusterGuard HA и Orochi. Наличие карточки означает релевантную реализацию/прототип, а не подтверждённую пригодность для production. Для Orochi отдельно установлен default-stub build path.

### Что было пропущено в первом проходе

Поиск GitHub по имени/описанию не охватывает реализации, упомянутые только в README. Отсутствие результата в web-выдаче также не означает отсутствие кода: среди новых находок есть прямые WAL/PartWAL эксперименты. Вывод первого прохода о насыщении оказался преждевременным; его нельзя использовать как свидетельство полного охвата.

В перепроверке выполнены **34 web-запроса, 25 разных GitHub repository queries и 8 дополнительных страниц**. Объединённая GitHub-выдача дала **1373 уникальных имени репозиториев**; это объём выдачи, не число реализаций и не число аудитов кода. Для 46 выбранных репозиториев читались первичные README/деревья/исходники; существенные новые утверждения проверялись по указанным ниже файлам.

### Дополнительные GitHub-запросы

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

Пагинация и границы:

- `raft postgres in:readme fork:false topic:postgresql`: страницы 1–2, последняя 18 результатов.
- `postgresql raft in:readme fork:false topic:postgresql`: страницы 1–2, последняя 21.
- `postgresql raft in:readme fork:false language:Rust`: страницы 1–3, последняя 84.
- `postgres raft wal in:readme fork:false`: страницы 1–5, последняя всё ещё 100. Это **ограниченная выборка**, не исчерпанная выдача.
- Общие README-запросы, а также языковые Java/Go/Python — первая страница до 100; выдача насыщена приложениями, учебными системами и deployment examples. Для C/C++/Haskell языковые выдачи оказались меньше лимита.
- README-поиск добавляет обнаружимость, но не заменяет проверку кода. Даже строки «Raft implemented» и наличие integration-файла оказались недостаточными: у Orochi есть default stubs, у Negroni — пустой feature без backend, у AlohaDB — неработающий GUC.

### Дополнительные web-запросы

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

Проверялись библиотеки и aliases, коммерческие продукты/форки, русский и китайский контекст, GitLab/Gitee, исторические проекты. GitLab дополнительно дал [Gitaly Raft migration](https://gitlab.com/gitlab-org/gitaly/-/tree/praefect-to-raft-migration-doc): это замена Praefect/PostgreSQL metadata store при репликации Git, не Raft-репликация самого PostgreSQL. [GitLab PostgreSQL HA](https://support.gitlab.com/hc/en-us/articles/31517254622364-Diagnosing-Patroni-cluster-failures-on-GitLab-Self-Managed) относится к семье Patroni/Consul, не к новой реализации WAL consensus.

### Новые закреплённые ревизии

| Репозиторий | Commit | Дата commit |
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

Для libraft лицензия BSD3 проверена в Cabal и LICENSE, для ClusterGuard — AGPL-3.0 LICENSE. Для ProtectDB и ShardPG точная лицензия доработок не установлена. Для Geryon README заявляет Apache-2.0, но LICENSE отсутствует в проверенном tree; для Orochi сам README оставляет license file pending. Эти заявления не превращены в установленную лицензию.

Дополнительные семейства и планы:

| Репозиторий | Commit | Дата commit |
| --- | --- | --- |
| [CyanPandas/ShardPG](https://github.com/CyanPandas/ShardPG) | [5cfe861e](https://github.com/CyanPandas/ShardPG/tree/5cfe861ea7a751d7dad9a84ca1031fbe5c7e71a3) | 2026-06-05 |
| [sealdb/metatroni](https://github.com/sealdb/metatroni) | [46b39a64](https://github.com/sealdb/metatroni/tree/46b39a64a23dff843337632d52b87d3cbc078d88) | 2026-08-14 |
| [jcfdeb/negroni](https://github.com/jcfdeb/negroni) | [24bbeee7](https://github.com/jcfdeb/negroni/tree/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc) | 2026-11-12 |
| [pgElephant/pgControlPlane](https://github.com/pgElephant/pgControlPlane) | [d2fa9e54](https://github.com/pgElephant/pgControlPlane/tree/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7) | 2025-10-24 |
| [pgElephant/rale](https://github.com/pgElephant/rale) | [ca08d067](https://github.com/pgElephant/rale/tree/ca08d06723dd29614f4cf589641339dc35f7af32) | 2025-09-03 |
| [Vern-AllWorks-LLC/alohadb](https://github.com/Vern-AllWorks-LLC/alohadb) | [8d197508](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115) | 2026-12-15 |
| [evansuslovich/pg-ha-orchestrator](https://github.com/evansuslovich/pg-ha-orchestrator) | [dd8e3451](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0) | 2026-10-18 |

ShardPG: main `CyanPandas/ShardPG` и проверенная более поздняя линия `xinrongpeng14-web/shardpg` различаются; документированные свойства не перенесены автоматически между ними. Широкое совпадение имён `pgcluster` также не объединяет VALKV-LABS и vontikov в один проект.

### Дополнительные исключения и ограничения реализации

| Кандидат | Проверенное основание |
| --- | --- |
| Negroni | Patroni-compatible Rust HA; etcd3/Kubernetes реализованы, embedded OpenRaft пока feature/план, не подключённый backend. [Источник](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/README.md). |
| Metatroni | Производная Patroni с MySQL extension; не новая независимая архитектура PG/Raft. [Источник](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/README.rst). |
| pgControlPlane / RALE | Suite/orchestration и standalone KV; не два новых WAL-Raft engines. [Источник](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/README.md). |
| AlohaDB | PG fork с Raft/GUC skeleton; README прямо говорит, что режим пока не действует. [Источник](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1886). |
| pg-ha-orchestrator | Собственный учебный Raft; вся PG-интеграция запланирована, но не начата. [Источник](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md). |
| decodeRing | Секрет-хранилище: PostgreSQL backend в single mode, Raft mode поддерживает SQLite; не PG+Raft путь. [Источник](https://github.com/decodeRing-core/dcdr/blob/381087fb1a07cf86877056cd586409d8e79d5c8e/README.md). |
| Lapidus | CDC/logical decoding; совпадение Raft связано с именем replication slot `walts_raft`, не consensus implementation. [Источник](https://github.com/JarvusInnovations/lapidus/blob/8140a6ca7d2ab46b97523726425093165a9f9435/README.md). |
| Gorgona/GFM | Собственный P2P HA/epoch/quorum-fencing механизм; не установлена реализация Raft по рассмотренным источникам. [Источник](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/readme.md). |
| Hanzo SQL | PG fork; README явно описывает Quasar consensus и отсутствие Raft/Patroni. [Источник](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/README.md). |
| Diplomat | Ruby Consul client с примером Rails/PostgreSQL config, не PG HA/replication engine. [Источник](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/README.md). |
| TurboDB | PG driver и Redis-native replicated-state adapter — разные компоненты; не доказательство PG-Raft. [Источник](https://github.com/qigao/turbodb/blob/7b9e747b04c52f54c7305245b47a891a2909be07/README.md). |
| SRAFT | ESP32 consensus/authentication; PostgreSQL используется для сбора экспериментальных метрик. [Источник](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/README.md). |
| Vec-H | Совпадение RAFT относится к GPU/ANN patch в benchmark stack, а не установленной PG consensus replication. [Источник](https://github.com/mageirakos/vec-h/blob/a6b62a0e502d11301634ae4b22788db75057a442/README.md). |
| CAUCHY | CRDT system, README противопоставляет его Raft/Paxos. [Источник](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/README.md). |

У Orochi не просто «не найден Raft»: [Makefile](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59) позволяет выбрать integration вместо stubs. Поэтому проект включён **как непроверенный прототип с опциональной интеграцией**; штатная сборка не принята за подтверждение consensus guarantees.

У [MogDB DCF](https://docs.mogdb.io/en/mogdb/v5.0/high-available-dcf/) введение упоминает Paxos/Raft, но описание algorithm modules — Multi-Paxos. Уточнение сохранено в смежных архитектурах, без объявления ещё одной подтверждённой Raft-поставки.

Дополнительные кандидаты второго направления (собственный engine или PG wire, не native PG WAL):
[vul-os/basin](https://github.com/vul-os/basin/blob/1d5fa7e68a8a817ee1e87ef0385a55c1c4018bdf/README.md), [tamnd/rupg](https://github.com/tamnd/rupg/blob/2d7f17d20309c16a14340d2dcf87d12a92d2f6be/README.md), [angarabase/angarabase](https://github.com/angarabase/angarabase/blob/68ba0cd5fad5a6d4ca87ec1c4ad87d106d26f1c0/README.md), [vijyant145/avgres](https://github.com/vijyant145/avgres/blob/13e640a3b73154ed8ac9e8bae151f02f28bc740e/README.md), [mirkobrombin/go-elephant](https://github.com/mirkobrombin/go-elephant/blob/5fecee63ebbe3343dd52d1235dc4757f8c1135aa/README.md), [falcondb-lab/falcondb](https://github.com/falcondb-lab/falcondb/blob/f4ebe8091ec83f6d705083b675dcafa1eb8f0827/README.md), [poyrazK/cloudSQL](https://github.com/poyrazK/cloudSQL/blob/d9dc734a663cca3a925470269f46d164c8a5f006/README.md), [gentialiaj411/trans-db](https://github.com/gentialiaj411/trans-db/blob/52ad9237396ec22d3e491f0a70738ec2de2a045c/README.md), [alex-dukhno/isomorphicdb](https://github.com/alex-dukhno/isomorphicdb/blob/32e657a9f6ebc8551f7fbaca83292c4b92f44a96/README.md), [zoid-archive/fakegres](https://github.com/zoid-archive/fakegres/blob/03f49b25e87e530e040247c241419ec3b7e19099/README.md), [Pranav2612000/distributed-postgres-POC](https://github.com/Pranav2612000/distributed-postgres-POC/blob/e8c3029b7387df6afde474937d0b780c1fd66761/README.md), [jeckscolari/elefantdb](https://github.com/jeckscolari/elefantdb/blob/3981249a8cf866eb0eeab4a3829f4e10eed74e02/README.md).
Статус собственно Raft каждой из этих СУБД здесь не удостоверяется; часть README описывает планы, а не работающий протокол.

### Что осталось открытым после перепроверки

Обзор стал существенно полнее, но **полный охват всех существующих решений не доказан**. Остались невычерпанные широкие GitHub README-выдачи, неиндексируемые/закрытые разработки, часть alternate branches и другие хостинги без полного API-обхода. Прикладные системы, просто использующие PG и Raft рядом, не перечисляются исчерпывающе; реестр выделяет инженерные интеграции, а PG-store/command-wrapper примеры сохранены отдельным классом.

Сборки и испытания не выполнялись. Повторный поиск добавил карточки и уточнил классификацию, но не заменил будущий архитектурный аудит. Новых файлов/пустых solution-каталогов в этой перепроверке не создавалось.


## Исходниковый этап, 2026-12-17

[Реестр](research-progress.ru.md) учитывает 59 checkout/58 двуязычных досье с точными ревизиями и границами проверки. Четыре unpinned ссылки (HyperionDB fork, Canonical watcher, NestJS app, mha4rdb) один раз разрешены в HEAD и прочитаны по этому SHA; исходные discovery pins незаметно не обновлялись.

Исправления по коду: Rust compute quan — stock PG16/archive_command, не описанный README patched path; default SQL pg_broker — 0.2.0; Python wrapper применяет DAO только на лидере. В PgVisor есть компоненты OpenRaft, но активные выборы — HTTP polling/minimum ID. Hanzo SQLHA и Gorgona GFM содержат настоящие PG HA adapters с custom/external protocols; исключаются именно из доказанного **Raft**, не из PG HA вообще. Текущий membership ShardPG существенно отличается от старого audit без joint consensus.

Основания — в досье: code lines, выполненные тесты, непроверенные failure scenarios. Other-engine/PG-wire-only из track 2 вне PG-engine прохода. План протокола/private engine не равен реализованному public adapter.


## Deep source pass — 2026-12-18

В выбранном реестре39 пар углублённого анализа и19 ограниченных проверок исключений/доступности. [Актуальный охват](deep-coverage.ru.md), [корневые проблемы](integration-problems.ru.md), [выполненные проверки/ограничения](deep-tests.ru.md). Searchlog сохраняет discovery history и исходные ссылки; это не актуальная source-proof matrix. Финальная локальная проверка не перепроверяла12 исторических pinned README refs вне checkout registry и один mutable historical raw URL — см. deep-verification.json. Они не используются как safety evidence новых выводов.
