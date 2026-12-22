# Raft для PostgreSQL: реестр существующих решений

[English](README.md) | Русский

**Очередь изучения:** [приоритеты проектов, сегменты и цели чтения](study-priorities.ru.md).

**Вопросы к каждой реализации:** [шесть вопросов архитектурного анализа](analysis-questions.ru.md).

**Досье девяти проектов:** начните с того, что видит клиент, затем изучите механизм и его ограничения.
В оглавлении каждого досье есть ссылки на руководство по администрированию, выводы для проектирования и исходное исследование.
[Очередь изучения](study-priorities.ru.md) определяет приоритеты. В таблице проекты сгруппированы по цели сравнения.

| Проект | Вопрос для PGiraffe | Краткие ответы | Проверки и планы |
| --- | --- | --- | --- |
| [dirac/pg-raft](dirac-pg-raft/README.ru.md) | [Что происходит с открытыми сессиями, когда прокси переключается на новый primary?](dirac-pg-raft/user-experience.ru.md) | [Журнал операций с WAL](dirac-pg-raft/analysis-brief.ru.md) | [Сброс на диск, восстановление и переключение](dirac-pg-raft/experiments.ru.md) |
| [Neon](neon-safekeepers/README.ru.md) | [Что сохраняется при замене вычислительного узла?](neon-safekeepers/user-experience.ru.md) | [Согласование WAL](neon-safekeepers/analysis-brief.ru.md) | [Safekeeper](neon-safekeepers/experiments.ru.md) |
| [PolarDB](polardb-x-paxos/README.ru.md) | [Когда клиент SQL может получить ответ об успехе?](polardb-x-paxos/user-experience.ru.md) | [Согласование позиций WAL](polardb-x-paxos/analysis-brief.ru.md) | [X-Paxos](polardb-x-paxos/experiments.ru.md) |
| [BiHA](biha/README.ru.md) | [Как клиент находит лидера, готового принимать запись?](biha/user-experience.ru.md) | [Правила выборов и репликации по документации](biha/analysis-brief.ru.md) | [Поведение продукта](biha/experiments.ru.md) |
| [Patroni](patroni-raft/README.ru.md) | [Когда клиенты могут переподключиться после смены лидера?](patroni-raft/user-experience.ru.md) | [Управляющее состояние и синхронная репликация](patroni-raft/analysis-brief.ru.md) | [Политика высокой доступности](patroni-raft/experiments.ru.md) |
| [pg_auto_failover](pg-auto-failover/README.ru.md) | [Когда новый primary может принимать запись?](pg-auto-failover/user-experience.ru.md) | [Высокая доступность с монитором](pg-auto-failover/analysis-brief.ru.md) | [Монитор и процессы keeper](pg-auto-failover/experiments.ru.md) |
| [PostgreSQL](postgresql-synchronous-replication/README.ru.md) | [Что гарантирует синхронная фиксация транзакции?](postgresql-synchronous-replication/user-experience.ru.md) | [Штатные механизмы](postgresql-synchronous-replication/analysis-brief.ru.md) | [Синхронная репликация](postgresql-synchronous-replication/experiments.ru.md) |
| [pgElephant/pgraft](pgelephant-pgraft/README.ru.md) | [Чем результат операции с ключом и значением отличается от фиксации SQL-транзакции?](pgelephant-pgraft/user-experience.ru.md) | [Состояние расширения](pgelephant-pgraft/analysis-brief.ru.md) | [Адаптер Raft](pgelephant-pgraft/experiments.ru.md) |
| [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/README.ru.md) | [Меняется ли primary PostgreSQL после выборов лидера среди фоновых процессов?](masahiko-sawada-pg-raft/user-experience.ru.md) | [Прототип выборов](masahiko-sawada-pg-raft/analysis-brief.ru.md) | [Работа фонового процесса](masahiko-sawada-pg-raft/experiments.ru.md) |

Девять досье дополняют [исходное сравнение](../consensus-comparison.md).
Числа ниже относятся к исходному обзору. План эксперимента не подтверждает результат.

**Способы интеграции с PostgreSQL:** [общая классификация для проектных разборов](integration-classification.ru.md).

**Проверка дельты перед коммитом:** [согласованность корпуса, исправления и пределы проверки](commit-review.ru.md).

**Содержательная перепроверка 2026-12-18:** [оценка глубины и исправления](architecture-recheck.ru.md), [по всем 58 досье](architecture-recheck-matrix.ru.md). Корпус полезен для сравнения конкретных путей; полный lifecycle и весь доступный source равномерно не закрыты.

**Углублённый проход 2026-12-18:** [12 корневых проблем](integration-problems.ru.md), [архитектурное сравнение](architecture-comparison.ru.md), [39 deep /19 boundary: охват](deep-coverage.ru.md), [выполненные проверки](deep-tests.ru.md), [актуальный checkpoint](research-progress.ru.md). Полная lifecycle/safety verification не заявляется.

**Перепроверка качества:** [полнота каждого досье и исправления](quality-review.ru.md); [native PG: commit, MVCC, replay и точки интеграции](pg-integration-boundaries.ru.md).

**Проверено: 17 декабря 2026 года. Этап 1 — поиск и техническая классификация.** Источники: публичная документация, исходники конкретных ревизий, публикации разработчиков. На этапе поиска сборка и испытания не проводились. Последующие проверки исходников описаны отдельно ниже; корректность реализаций не удостоверяется.

Реестр содержит **33 карточки решений и прототипов**, включая прикладные обёртки и использование PostgreSQL как хранилища Raft. Повторный поиск 2026-12-17 добавил 12 проектов, пропущенных первым проходом. Родственные копии, планы, неподтверждённые заявления и другие алгоритмы перечислены отдельно. Это не число полноценных реализаций консенсусной репликации PostgreSQL WAL и не гарантия буквальной полноты всего интернета.

[Методика, запросы, ревизии и ограничения поиска](search-log.ru.md). [Общая схема исследования](../README.ru.md).

**Этап 2 — исходниковый разбор:** 59 закреплённых checkout, 58 двуязычных досье. [Архитектурное сравнение](architecture-comparison.ru.md), [реестр, глубина и checkpoint](research-progress.ru.md), [ревизии](source-manifest.json). Проверенные call paths, неполные интеграции и границы закрытого кода разделены; это не полный safety audit.

## Классы

| Код | Объект консенсуса |
| --- | --- |
| **W** | Физический WAL или распределённый слой хранения PostgreSQL. |
| **T** | Решения о фиксации транзакций; передача изменений может идти отдельно. |
| **C** | Управление: primary, состав, leader lock, конфигурация, маршрутизация. |
| **K** | Ограниченный API или собственное KV-состояние. |
| **E** | Прототип выборов без завершённой репликации данных. |
| **R** | Raft над прикладными командами; PostgreSQL как локальное хранилище. |

**Raft управляющего состояния не распространяет автоматически свои гарантии на отдельный WAL.** Для такого HA-протокола дополнительно важны sync replication, допустимость кандидата, fencing и recovery. Варианты Parallel-RAFT, Raft-inspired и обычный Raft не считаются тождественными.

## Сравнительный реестр

Публичный код и коммерческая модель — независимые характеристики. «Модель не установлена» означает отсутствие проверенных сведений о платной поставке, а не запрет коммерческого использования. Лицензия указана для рассмотренного компонента.

| № | Решение / разработчик | Класс | Код / лицензия | Поставка и статус |
| --- | --- | --- | --- | --- |
| 1 | [pg-raft / dirac](#1-pg-raft--dirac) | W | Публичный, MIT | Эксперимент; production-опыт не заявлен. Модель не установлена. |
| 2 | [PolarDB for PostgreSQL Enterprise / Alibaba Cloud](#2-polardb-for-postgresql-enterprise--alibaba-cloud) | W, Parallel-RAFT | Рассмотренный storage-компонент публично не найден; лицензия не установлена | Коммерческий облачный продукт; публичная документация. |
| 3 | [PGD / EDB](#3-pgd--edb) | T + C | Актуальный Raft-код публично не найден; условия вендора | Коммерческий продукт; рассмотрена документация 6.4.0. |
| 4 | [BiHA / Postgres Professional](#4-biha--postgres-professional) | C | Закрытый BiHA; точная лицензия компонента не проверена | Коммерческая поставка Postgres Pro; документация Enterprise 18. |
| 5 | [HyperionDB / pg_replica](#5-hyperiondb--pg_replica) | C | Публичный, AGPL-3.0 | Автор заявляет production-использование; PGXN маркирует релизы stable. Независимо не проверено. |
| 6 | [pg_raft / dreamoutbox](#6-postgresql-raft-extension--dreamoutbox) | C | Публичный; лицензия не установлена | Реализованный PG18-прототип/проект; модель и production-зрелость не установлены. |
| 7 | [pgbattery / electricapp](#7-pgbattery--electricapp) | C | Публичный, AGPL-3.0 | Alpha по README; AGPL source и отдельное коммерческое предложение описаны в LICENSE_COMMERCIAL. |
| 8 | [pg-ha / seraphico](#8-pg-ha--seraphico) | C | Публичный, Apache-2.0 | Реализация с описанными инвариантами и незакрытыми задачами; модель не установлена. |
| 9 | [PgVisor / dreamoutbox](#9-pgvisor--dreamoutbox) | C | Публичный; лицензия не установлена | Supervisor/proxy; модель и production-зрелость не установлены. |
| 10 | [pg-agent-rs / ophymx](#10-pg-agent-rs--ophymx) | C | Публичный, MIT OR Apache-2.0 | Версия workspace 0.10.1; модель не установлена. |
| 11 | [Patroni / contributors](#11-patroni) | C | Публичный, MIT | Развиваемый HA manager; собственный Raft DCS помечен deprecated. |
| 12 | [Stolon / Sorint.lab](#12-stolon--sorintlab) | C, внешний DCS | Публичный, Apache-2.0 | Историческая реализация; рассмотренная ветка заканчивается коммитом 2023 года. Текущая поддержка не установлена. |
| 13 | [pgcluster / vontikov](#13-pgcluster--vontikov) | C, внешний DCS | Публичный, MIT | Репозиторий archived; рассмотренный commit 2021 года. |
| 14 | [PgDog Enterprise / PgDog](#14-pgdog-enterprise) | C + K | CE AGPL-3.0; Helm MIT; Raft core EE публично не найден | Коммерческий EE; отдельные Raft-функции в changelog помечены experimental. |
| 15 | [DB Branch / MaSuCcHI, contributors](#15-db-branch) | C | Публичное ядро, Apache-2.0 | GA 1.0 по README; бесплатное ядро и платные модули. |
| 16 | [pgraft / pgElephant](#16-pgraft--pgelephant) | K + C | Публичный, MIT | SQL extension 2.0.0; проверенный путь не реализует произвольный SQL apply. Модель не установлена. |
| 17 | [pg_raft / Masahiko Sawada](#17-pg_raft--masahiko-sawada) | E | Публичный; лицензия не установлена | WIP/experimental; log replication не завершена. |
| 18 | [pg_leader / extio1](#18-pg_leader--extio1) | E, Raft-inspired | Публичный, MIT | Ограниченный прототип выборов; модель не установлена. |
| 19 | [RaftWithPostgresAsStore / Artur Marek Nowak](#19-raftwithpostgresasstore) | R | Публичный; лицензия не установлена | Учебная реализация; snapshots/restore не завершены. |
| 20 | [raft-postgres-wrapper / tarunannapareddy](#20-raft-postgres-wrapper) | R | Публичный; лицензия не установлена | Прикладной Python-прототип, консенсусное состояние в памяти. |
| 21 | [HighGo HA / HighGo](#21-highgo-ha--highgo) | C | Raft-сервис публично не найден; лицензия не установлена | HA-продукт вендора; условия поставки и версия описанного Raft-компонента не установлены. |
| 22 | [Shahrah / rs-alireza](#22-shahrah--rs-alireza) | C | Публичный, MIT | PG-прокси; production-зрелость и модель не установлены. |
| 23 | [ProtectDB / ssudarshaniitb](#23-protectdb--ssudarshaniitb) | R, modified PG | Публичный; лицензия доработок не установлена | Исследовательский deterministic-execution fork; не vanilla PG. |
| 24 | [ShardPG / pg_partdist](#24-shardpg--pg_partdist) | W + T + C, прототип | Публичный; лицензия проекта не установлена | PG16/Citus, патчи ядра; README прямо исключает production-применение. |
| 25 | [pg_broker / justusepostgres](#25-pg_broker--justusepostgres) | K + R, прототип | Публичный, Apache-2.0 | Экспериментальные OpenRaft storage/apply adapters; основной gateway их не использует. |
| 26 | [libraft / Adjoint, aravindgopall](#26-libraft--adjoint) | R, log storage | Публичная копия, BSD3 по Cabal/LICENSE | Историческая Haskell-библиотека; актуальная поддержка не установлена. |
| 27 | [pgcluster / VALKV-LABS](#27-pgcluster--valkv-labs) | C | Публичный, Apache-2.0 | Embedded OpenRaft HA manager/proxy; модель и production-зрелость не установлены. |
| 28 | [quan-postgres-db / jianshangquan](#28-quan-postgres-db--jianshangquan) | W, прототип | Публичный; лицензия не установлена | Raft/S3-эксперимент рядом с отдельной Go-реализацией; Raft log не переживает restart. |
| 29 | [PgFacade / 3ilib0ba](#29-pgfacade--3ilib0ba) | C | Публичный; лицензия не установлена | Java/Docker HA-проект; рассмотренный commit 2024 года. Поддержка не установлена. |
| 30 | [sql-raft / euforia](#30-sql-raft--euforia) | C, выборы/роли | Публичный; лицензия не установлена | Исторический Go/HashiCorp Raft HA-прототип, commit 2016 года. |
| 31 | [Geryon / GeryonProxy](#31-geryon--geryonproxy) | C | Публичный; README заявляет Apache-2.0, LICENSE не найден | Multi-DB proxy/pooler; модель и production-зрелость не установлены. |
| 32 | [ClusterGuard HA / dgudgh](#32-clusterguard-ha--dgudgh) | C | Публичный, AGPL-3.0 | README описывает PG-поставку с 2.2 и коммерческие enterprise upgrades; подтверждение production относится к MySQL. |
| 33 | [Orochi DB / howlerops](#33-orochi-db--howlerops) | T/C, прототип | Публичный; README оставляет лицензию pending | Raft integration выбирается при сборке; по умолчанию используются stubs. |

## Краткие досье

Для всех досье дата проверки — **2026-12-17**. Статус и лицензия — в таблице; точные ревизии также собраны в [журнале](search-log.ru.md#ревизии-и-основания-проверки).

### 1. pg-raft / dirac

[Разбор исходников](dirac-pg-raft/README.ru.md).

**Ревизия:** [c7e4fd01](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). C++, собственный Raft рядом с PG. WAL-операции и bytes проходят через consensus log; ledger объединяет index/term, описание операции и payload. Материализованные WAL-файлы остаются отдельными копиями. Основной путь перехватывает WAL через FUSE; есть вариант с патчем PostgreSQL и hooks. [Хранение](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md), [hooks](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c).

**Значимость:** непосредственный пример границы между Raft commit и выдачей WAL standby. **Проверить далее:** различия flush-gated и sync-rep-commit режимов, recovery, compaction, timeline и ограничения настроек. Проект сам ведёт список нерешённых вопросов корректности. [WAL sender](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/wal_sender.md), [TODO](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/todo.md).

### 2. PolarDB for PostgreSQL Enterprise / Alibaba Cloud

**Версия источника:** Enterprise Edition, страница обновлена 2026-10-12. PostgreSQL-движок использует отделённое распределённое хранилище; data files и redo находятся на storage nodes. Вендор прямо указывает Parallel-RAFT для согласованности реплик хранения. Это Raft-производный storage-протокол, а не стандартный AppendEntries над неизменённым PG WAL. [Документация PG-редакции](https://www.alibabacloud.com/help/en/polardb/polardb-for-postgresql/what-is-polardb-pg-enterprise).

**Значимость:** консенсус ниже SQL/compute. **Не установлено:** формат consensus entries, точная связь с WAL, commit/apply и recovery-протокол коммерческого storage. Открытый исторический X-Paxos-вариант PolarDB не подменяет эти сведения.

### 3. PGD / EDB

**Проверена документация 6.4.0.** Названия: EDB Postgres Distributed / Postgres AI Distributed; BDR — компонент расширения, а не отдельная современная реализация. Данные передаются логической репликацией; Raft также обслуживает группы и write-leader routing. [Архитектура 6.1](https://www.enterprisedb.com/docs/pgd/6.1/overview/basic-architecture/).

**Важное расширение класса:** в 6.4 Quorum Commit с `commit_decision = raft` проводит решение о commit через встроенный Raft после необходимых подтверждений; Raft используется и при разрешении незавершённых транзакций. Это согласование результата транзакции, а не обязательное помещение её полного payload в Raft log. [Quorum Commit 6.4](https://www.enterprisedb.com/docs/pgd/6.4/commit-scopes/quorum-commit/using-quorum-commit/).

**Значимость:** стык logical replication и согласованного решения. **Проверить далее:** содержимое Raft log, persistence prepared state, recovery и ограничения commit scopes. Коммерческая поставка подтверждается [релизом вендора](https://www.enterprisedb.com/press-releases/edb-releases-pgd-64-quorum-commit-bringing-true-distributed-consistency-mission); публичный актуальный Raft-код не найден.

### 4. BiHA / Postgres Professional

**Проверена Enterprise 18.** Интегрированное расширение/доработки Postgres Pro. Документация называет quorum/term и выборы основанными на Raft; пользовательские данные идут физической streaming replication в sync/async режимах. Есть служебное состояние BiHA, рефери с WAL и без него. [Архитектура](https://postgrespro.ru/docs/enterprise/18/biha-architecture).

**Значимость:** близкая к native PG HA-интеграция. **Не установлено по открытым материалам:** полный внутренний протокол, отображение Raft log на WAL и наличие consensus gate перед replay. Закрытость BiHA также отмечена в [публичном обсуждении 2025 года](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). Не считаем синхронное подтверждение WAL само по себе полным textbook Raft.

### 5. HyperionDB / pg_replica

[Разбор исходников](hyperiondb/README.ru.md).

**Ревизия:** [e19a55a1](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77). Rust/pgrx + OpenRaft внутри background worker. Raft-команда — решение о primary; физическая streaming replication передаёт пользовательский WAL. [Тип `Decision`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L37), [архитектура](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/docs/ARCHITECTURE.md).

**Значимость:** embedded control plane, sync quorum и возврат старого primary. **Проверить далее:** LSN/timeline-правила, связь голосования с подтверждениями записи и fencing. PGXN-релиз и GitHub-head не отождествляем: [PGXN 0.6.5](https://pgxn.org/dist/pg_replica/0.6.5/) указывает stable-релизы, но не удостоверяет текущую ветку.

### 6. postgresql-raft-extension / dreamoutbox

[Разбор исходников](dreamoutbox-pg-raft/README.ru.md).

**Ревизия:** [0e0731ea](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). C/PGXS, собственный Raft в PG18 background worker. Реплицируемая команда `SET_PRIMARY` разрешает смену роли; далее настраиваются promotion, upstream и synchronous standbys. WAL проходит обычной streaming replication. [Команды](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_cmd.h), [действия PG](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c).

**Значимость:** компактная интеграция ролей в PG. **Проверить далее:** storage term/vote, vote freshness, lease/fencing и восстановление. Подтверждение назначения primary не равно подтверждению каждого WAL-диапазона.

### 7. pgbattery / electricapp

[Разбор исходников](pgbattery/README.ru.md).

**Ревизия:** [d1b5e629](https://github.com/electricapp/pgbattery/tree/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4). Rust + OpenRaft. Consensus state описывает состав, режимы и полномочия; `raft.db` отделён от PGDATA, WAL передаётся streaming replication. [Команды](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/governor/state_machine.rs#L490), [архитектура](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/docs/ARCHITECTURE.md).

**Значимость:** gateway различает переносимое idle-соединение и запрос в полёте; при неизвестном исходе отправляет ошибку, а не молча повторяет SQL. [Failover handler](https://github.com/electricapp/pgbattery/blob/d1b5e629ffa6bd7f9dbbaf99f39589116f4d62b4/src/gateway/handlers/failover.rs#L348). **Проверить далее:** мигрируемое состояние сессии, sync set, свежесть кандидата, leases и чтения. Заявленные TLA+/chaos-проверки нами не повторялись.

### 8. pg-ha / seraphico

[Разбор исходников](seraphico-pg-ha/README.ru.md).

**Ревизия:** [368404b7](https://github.com/seraphico/pg-ha/tree/368404b7d5996dff08e3557ea38365f214c86d17). Rust/OpenRaft DCS, KV/CAS/TTL leader lock, внешний HA agent и TCP proxy. Consensus log — служебный WAL DCS; PG WAL реплицируется отдельно. [State machine](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/crates/pg-ha-dcs/src/state_machine.rs), [контракт](https://github.com/seraphico/pg-ha/blob/368404b7d5996dff08e3557ea38365f214c86d17/docs/en/invariants.md).

**Значимость:** явный разбор переходов роли, membership и quorum sync. **Проверить далее:** состав двух кворумов, restart/rejoin и зависимость fencing от времени. Описанные invariants — контракт автора, а не результат нашего аудита.

### 9. PgVisor / dreamoutbox

[Разбор исходников](pgvisor/README.ru.md).

**Ревизия:** [7e335d26](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Rust supervisor и L7 proxy с компонентами OpenRaft. Реальные выборы используют HTTP polling; Raft runtime не подключён к поставляемым executables. Объявленные control entries содержат узлы, роли и KV; SQL/WAL обслуживает PG. Архив WAL и basebackup — отдельный backup pipeline. [Команды](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/types.rs), [WAL pipeline](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/PGVISOR_WAL.md).

**Значимость:** orchestration, bootstrap и клиентская маршрутизация. **Проверить далее:** гарантии buffering/retry, открытые транзакции и lease fencing. Архивирование WAL не означает его Raft-фиксацию.

### 10. pg-agent-rs / ophymx

[Разбор исходников](pg-agent-rs/README.ru.md).

**Ревизия:** [5e5a1d1c](https://github.com/ophymx/pg-agent-rs/tree/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2). OpenRaft + redb; агент для PostgreSQL/pgpool-II. Согласует lease/CAS полномочий, при этом Raft leader не обязан быть PG primary. [Consensus adapter](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/crates/pg-agent-core/src/raftconsensus.rs#L1), [лицензия workspace](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/Cargo.toml#L9).

**Значимость:** отдельный разбор того, почему корректный lease без связи с write path не гарантирует сохранность ACK. Реализация связывает полномочия с sync replication и выбором кандидата. [Quorum commit](https://github.com/ophymx/pg-agent-rs/blob/5e5a1d1c9bea187f91e8522b228997b95d6b4ea2/docs/quorum-commit.md). **Проверить далее:** окна переключения upstream, restart и условия подтверждения транзакций.

### 11. Patroni

[Разбор исходников](patroni-raft/README.ru.md).

**Ревизия:** [b6d00ee4](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab). HA manager; встроенный Raft DCS использует PySyncObj для служебного KV. Другие варианты используют внешний DCS, в том числе etcd/Consul; данные передаются streaming replication. [Код backend](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py).

**Статус:** Patroni 5.0.0 выпущен 2026-12-16; собственный Raft backend в текущей документации deprecated. [Релиз](https://www.postgresql.org/about/news/patroni-500-released-3494/), [пометка backend](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/ENVIRONMENT.rst#L139). **Значимость:** эталон для сравнения внешнего control plane. **Проверить далее:** конкретный DCS и sync/quorum mode; гарантии одного режима нельзя переносить на остальные.

### 12. Stolon / Sorint.lab

[Разбор исходников](stolon/README.ru.md).

**Ревизия:** [bcea7a75](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6). Keepers/sentinels/proxy, внешний store etcd/Consul/Kubernetes и physical streaming replication. Собственный WAL-Raft engine не заявлен. [README](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/README.md).

**Значимость:** альтернативное разделение orchestration и PG. **Проверить далее:** sync policy и fencing. Давний commit не доказывает прекращение всех форм поддержки; текущая поддержка не установлена.

### 13. pgcluster / vontikov

[Разбор исходников](vontikov-pgcluster/README.ru.md).

**Ревизия:** [86e4b03a](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5). PG и мониторинговый агент в Docker image; внешний etcd либо Stoa для leader election/cluster state. Репозиторий archived. [README](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/README.md).

**Значимость:** исторический DCS-based вариант. **Не установлено:** подробный data-path контракт и актуальная поддержка. Не считаем его отдельным consensus WAL движком.

### 14. PgDog Enterprise

[Разбор исходников](pgdog/README.ru.md).

**Ревизии:** CE [0c361f79](https://github.com/pgdogdev/pgdog/tree/0c361f79a14f68550fd644341da18c0fd7af7827), Helm [75bf119b](https://github.com/pgdogdev/helm-ee/tree/75bf119b05bef5407abf866faacc634ec22cb50a). EE использует Raft для HA control plane, maintenance state и распределённых sequence values. Changelog разделяет AGPL CE и Enterprise license; публичный MIT Helm chart описывает `raft.redb`, но не раскрывает реализацию consensus core. [EE changelog](https://github.com/pgdogdev/pgdog/blob/0c361f79a14f68550fd644341da18c0fd7af7827/CHANGELOG-ENTERPRISE.md), [deployment](https://github.com/pgdogdev/helm-ee/blob/75bf119b05bef5407abf866faacc634ec22cb50a/README.md#L57).

**Значимость:** коммерческий proxy/control-plane и ограниченный согласуемый API. **Не установлено:** Raft library, формат entries и связь с транзакционным WAL. Нельзя приписывать MIT-лицензию chart самому EE. Experimental-маркеры относятся к перечисленным в changelog функциям, а не автоматически ко всему продукту.

### 15. DB Branch

[Разбор исходников](db-branch/README.ru.md).

**Ревизия:** [227b2b86](https://github.com/db-branch/db-branch/tree/227b2b86c4fc4cd9f28e847ee77679545afd8fe5). Управляет PostgreSQL/MySQL branches на ZFS. HashiCorp Raft/raft-boltdb согласует реестр bases, branches, nodes, operations и конфигурацию; это metadata plane, не поток SQL/WAL. [FSM](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/fsm.go), [storage](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/internal/infrastructure/raftstore/store.go).

**Поставка:** Apache-2.0 core и платные модули по [README](https://github.com/db-branch/db-branch/blob/227b2b86c4fc4cd9f28e847ee77679545afd8fe5/README.md). **Значимость:** пример состава, снапшотов и административных операций. **Не установлено:** гарантии HA пользовательских транзакций; управление репликацией snapshots не приравниваем к Raft каждого изменения PG.

### 16. pgraft / pgElephant

[Разбор исходников](pgelephant-pgraft/README.ru.md).

**Ревизия:** [bc816afe](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54), control version 2.0.0. C/Go bridge к etcd-io/raft, SQL API и собственный KV store. Committed entries передаются в C apply-очередь. **Проверенный worker не имеет database connection/transaction и явно отклоняет произвольный SQL apply**; наличие ниже `SPI_execute` не делает путь рабочим. [Apply guard](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L86), [worker](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L206).

**Значимость:** embedding Raft и KV/API. **Не подтверждено:** автоматическая репликация всех SQL-транзакций или native WAL. Маркетинговое «log replication» относится к собственному consensus log, пока иной путь не установлен кодом.

### 17. pg_raft / Masahiko Sawada

[Разбор исходников](masahiko-sawada-pg-raft/README.ru.md).

**Ревизия:** [320d2cb8](https://github.com/MasahikoSawada/pg_raft/tree/320d2cb89a5a971ed2b3f9430b16a5ed20344da1), SQL version 1.0. Экспериментальное C-расширение: worker, node/group management, election RPC через SQL/libpq. В checklist log replication и join/part не завершены. [README и TODO](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md).

**Значимость:** прототип интеграции выборов. **Не установлено:** завершённый устойчивый replication protocol. Наличие таблиц log и AppendEntries RPC не снимает это ограничение.

### 18. pg_leader / extio1

[Разбор исходников](pg-leader/README.ru.md).

**Ревизия:** [14a3e656](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756). C-расширение с Raft-inspired leader election и Linux network-namespace test stand. Сам автор ограничивает назначение выбором лидера. [Описание](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/README.md).

**Значимость:** коммуникация и воспроизведение partitions. **Не установлено:** репликация пользовательских данных, WAL или законченный Raft log.

### 19. RaftWithPostgresAsStore

[Разбор исходников](raft-with-postgres-as-store/README.ru.md).

**Ревизия:** [15c76f2c](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2). Artur Marek Nowak; Go/HashiCorp Raft. Через GORM хранит log, stable state и KV FSM в таблицах PostgreSQL. PG обеспечивает локальную persistence записей самого Raft. [Setup](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go), [storage/FSM](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go).

**Значимость:** PG как storage adapter. **Ограничение:** snapshot/restore содержат незавершённые методы. Это не кластерная репликация произвольных PG-таблиц; атомарность apply и прогресса требует отдельной проверки.

### 20. raft-postgres-wrapper

[Разбор исходников](raft-postgres-wrapper/README.ru.md).

**Ревизия:** [3977d25f](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93). Python/HTTP и собственный Raft-like протокол над командами CartDAO. DAO исполняется только на лидере после prototype response-counting condition, followers это действие в PG не исполняют; term/log/staged в рассмотренном коде находятся в памяти. [Node](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py).

**Значимость:** минимальная иллюстрация command → consensus → PG. **Ограничение:** устойчивое хранение консенсусного состояния не установлено; прототип нельзя считать crash-safe репликацией PostgreSQL.

### 21. HighGo HA / HighGo

**Источник без номера версии:** вендор описывает Raft-сервис как распределённую KV-базу для состояния и информации об узлах; агенты управляют процессами HGDB и передают сведения этому сервису. Это управляющее состояние, не доказательство Raft-репликации пользовательского WAL. [Описание Raft-сервиса](https://www.highgo.com/cloudPlatform/product/availability).

Отдельное описание HA-решения указывает DB_HA поверх streaming replication, sync/async режимы и VIP. **Значимость:** вендорский вариант разделения управления и передачи данных. **Не установлено:** соответствие версий двух описаний, Raft library, log storage, гарантии выборов и условия поставки. Raft-страница прочитана через поисковую копию: прямое открытие инструментом недоступно; точную реализацию это не подтверждает. [HA-архитектура](https://www.highgo.com/products-solutions/solutions/5).

### 22. Shahrah / rs-alireza

[Разбор исходников](shahrah/README.ru.md).

**Ревизия:** [ac057a6c](https://github.com/rs-alireza/shahrah/tree/ac057a6c7bf45395f33e74ff47d61486bd03ddfb). Rust PG-proxy для geo-sharding. OpenRaft согласует `SetTopology` и `KeyMoved`; собственный JSON-файл содержит log/vote/FSM. SQL выполняется на PostgreSQL backends; пользовательский WAL не является payload этого Raft. [Команды](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/types.rs), [store/apply](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs).

**Значимость:** согласованная маршрутизация и перемещение ключей. **Проверить далее:** crash durability JSON-store, атомарность смены маршрута и переноса данных, чтения follower-прокси. Консенсус топологии не доказывает консенсус каждого изменения PG.

### 23. ProtectDB / ssudarshaniitb

[Разбор исходников](protectdb/README.ru.md).

**Ревизия:** [ab4f19d5](https://github.com/ssudarshaniitb/protectdb/tree/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7). Доработанный PostgreSQL с Aria/BCDB deterministic execution, C++ gateway и NuRaft. Raft log содержит запросы/SQL batches; callback `commit()` разбирает их и ставит в очередь PG executor. Отдельный segmented Raft log не заменяет внутреннее журналирование PG. [Callback](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351), [очередь исполнения](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587), [Raft storage](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_log_store.cxx).

**Значимость:** иной вариант интеграции — согласовать команды до исполнения в изменённом движке. **Не установлено:** полнота поддерживаемого SQL, все источники детерминизма, граница ACK клиенту и crash-атомарность apply/progress. PostgreSQL-license badge в README не устанавливает лицензию всех доработок.

### 24. ShardPG / pg_partdist

[Разбор исходников](shardpg/README.ru.md).

**Проверенная линия:** [xinrongpeng14-web/shardpg, 4f4e5453](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). PG16 + Citus13.1, расширения `pg_partdist`/`pg_raft` и обязательные патчи ядра. Собственный C Raft: group 0 для управления, группы разделов для PartWAL; отдельный RDL хранит descriptors, commit/truncation/snapshot events. [Текущий обзор и ограничения](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/README.md), [RDL](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c), [PG/Raft boundary](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/raft_boundary.c).

**Значимость:** непосредственный эксперимент с WAL по разделам, quorum/apply и 2PC decisions. **Ограничение:** README прямо сообщает о незакрытых дефектах вплоть до потери/невидимости подтверждённых данных. Документы содержат старые и отменённые схемы, включая SQL `raft_log`; точное соответствие PartWAL/RDL/SQL-store надо установить по текущему коду. Документы ссылаются на линию [CyanPandas/ShardPG](https://github.com/CyanPandas/ShardPG); её main и проверенная линия имеют разные commits, не отождествляем их.

### 25. pg_broker / justusepostgres

[Разбор исходников](pg-broker/README.ru.md).

**Ревизия:** [ea011262](https://github.com/justusepostgres/pg_broker/tree/ea01126292720fd5376f5f1e67f2547c74613f37). PostgreSQL/pgrx event log с Kafka gateway. Опциональный `crates/cluster` хранит OpenRaft vote/journal в WAL-logged SQL tables; подтверждение PG COMMIT служит flush callback. Локальный apply committed-команды атомарно обновляет partition data и applied marker. [Storage adapter](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs), [application](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs).

**Значимость:** конкретный PG-backed Raft log и стык apply/progress. **Ограничение:** основной gateway/default SQL 0.2.0 не использует этот путь; экспериментальные migrations и alpha harness не составляют законченной сетевой репликации. [Статус и недостающие механизмы](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/docs/distributed-storage.md). Не считать готовым quorum broker или репликацией всех PG-таблиц.

### 26. libraft / Adjoint

[Разбор исходников](libraft-postgresql/README.ru.md).

**Проверенная публичная копия:** [aravindgopall/libraft, ac6776a1](https://github.com/aravindgopall/libraft/tree/ac6776a17aa87c7f7f2701af99972ff08cc28dea). Haskell Raft-библиотека Adjoint с `Raft.Log.PostgreSQL`: log entries с index/term/payload хранятся в SQL-таблице. PostgreSQL WAL обеспечивает локальную persistence SQL-операций; это не передача PG WAL через Raft. [Adapter](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs), [BSD3 manifest](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/libraft.cabal).

**Значимость:** исторический PG-as-log-store пример, пропущенный поиском по имени проекта. **Ограничение:** `RaftPersist` делегируется внешнему monad — нельзя заключить, что term/vote/FSM также лежат в PG. Исходная ссылка `adjoint-io/raft` возвращает 404; доступность актуального upstream и сопровождение не установлены.

### 27. pgcluster / VALKV-LABS

[Разбор исходников](valkv-pgcluster/README.ru.md).

**Ревизия:** [6941cb70](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Rust HA manager/proxy, stock PG и `vk-agent`. OpenRaft0.9 + sled согласуют `TopologyCommand`: primary, роли, upstream, LSN-наблюдения и sync-degraded state. Raft log/meta хранятся отдельно от PostgreSQL WAL. [Команды](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/commands.rs), [sled storage](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs).

**Значимость:** orchestration, proxy, репликация и управление sync policy в одном binary. **Проверить далее:** freshness/fencing, failover при деградации sync quorum, client/session guarantees. Это другой проект, не архивный `vontikov/pgcluster`.

### 28. quan-postgres-db / jianshangquan

[Разбор исходников](quan-postgres-db/README.ru.md).

**Ревизия:** [f407e6d2](https://github.com/jianshangquan/quan-postgres-db/tree/f407e6d251485ec7462f9e3d471e1ff4a4301ac4), именно `database-rust/`. В Rust-линии поставляется stock PG16 image с `archive_command`, рядом прототипы safekeeper/pageserver/S3; описание patched compute в README не подтверждается этим Dockerfile. Собственный упрощённый Rust Raft реплицирует `AppendWal`; после commit WAL попадает в object store/pageserver. Это близкий к Neon по разделению компонентов эксперимент, но другой consensus protocol. [Архитектура и ограничения](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/README.md), [Raft и apply](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs).

**Значимость:** WAL consensus вне compute. **Критическое ограничение:** автор прямо отмечает отсутствие persistent Raft log после restart; FPI-first replay ограничен. **Не установлено:** связь PG COMMIT ACK с quorum и полнота recovery. Более «hardened» Go-линия не удостоверяет Raft-вариант.

### 29. PgFacade / 3ilib0ba

[Разбор исходников](pgfacade/README.ru.md).

**Ревизия:** [e1d2e7da](https://github.com/3ilib0ba/PgFacade/tree/e1d2e7da1e37531943eef26e310211985c7bd03d). Java/Quarkus Docker orchestrator, pooler и WAL archiver. Собственный `pgfacade-protocol` Raft согласует сведения о PG-инстансах, настройки, switchover notifications, archive и load-balancer metadata. Пользовательские данные остаются в PG; archive pipeline не является Raft user-data log. [FSM](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/orchestration/src/main/java/com/lantromipis/orchestration/service/impl/raft/PgFacadeRaftStateMachineImpl.java).

**Значимость:** совмещение failover, backup и proxy. **Проверить далее:** durable term/vote/log, fencing и session state: рассмотренный `RaftServerOperationsLog` использует in-memory map; файловая persistence служебных объектов сама по себе не доказывает crash safety всего Raft. [Operations log](https://github.com/3ilib0ba/PgFacade/blob/e1d2e7da1e37531943eef26e310211985c7bd03d/pgfacade-protocol/src/main/java/com/lantromipis/pgfacadeprotocol/server/internal/RaftServerOperationsLog.java).

### 30. sql-raft / euforia

[Разбор исходников](sql-raft/README.ru.md).

**Ревизия:** [bb4ab091](https://github.com/euforia/sql-raft/tree/bb4ab091b98eaccbfa1677107f1822a6062183ae), 2016-07-20. Go/HashiCorp Raft с `raft.db` через raft-boltdb. Raft role observations вызывают PostgreSQL handlers для leader/follower configuration и basebackup; поддержка PG описана как >9.5. [Raft setup](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/raft.go), [PG driver](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/resource/pgsql/postgres.go).

**Значимость:** историческая embedded-Raft orchestration. **Ограничение:** FSM `Apply` фактически только пишет лог, snapshot пуст; пользовательские SQL/WAL через него не реплицируются. [FSM](https://github.com/euforia/sql-raft/blob/bb4ab091b98eaccbfa1677107f1822a6062183ae/raft/fsm.go). Лицензия, актуальная поддержка и crash/fencing guarantees не установлены.

### 31. Geryon / GeryonProxy

[Разбор исходников](geryon/README.ru.md).

**Ревизия:** [b789fa81](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Go proxy/pooler для PostgreSQL/MySQL/MSSQL. Собственный Raft согласует pool configs, proxy users, backend attach/detach и cache invalidation; отдельный `raft.log` хранит эти entries. PostgreSQL исполняет SQL независимо. [FSM](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/fsm.go), [Raft WAL](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go).

**Значимость:** replication управляющего состояния прокси. **Не установлено:** полнота live wiring, restart/partition guarantees и связь маршрутизации с fencing PG. README заявляет Apache-2.0, но файл LICENSE в проверенном tree не найден; это заявление, не подтверждённая лицензия файла.

### 32. ClusterGuard HA / dgudgh

[Разбор исходников](clusterguard-ha/README.ru.md).

**Ревизия:** [0151614b](https://github.com/dgudgh/ClusterGuard-HA/tree/0151614b86c69ba4af2605a7ebb3fb25d121251c), default branch `codex/2.2-postgresql`. Go/HashiCorp Raft + raft-boltdb: control metadata, writer/endpoint leases, operation locks и авторизация изменений. PG adapter работает с LSN/timeline, native replication, promotion и rejoin; WAL payload не помещён в control log. [Consensus](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/internal/consensus/raft.go), [PG execution](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/adapters/postgresql/execution.go).

**Поставка:** публичный AGPL-3.0 код; README описывает PG16.4 с серии 2.2 и подписные enterprise upgrades. **Значимость:** управляемое fencing и write-endpoint ownership. **Проверить далее:** lease-to-PG write path, отказ controller majority и повтор операции. Подтверждение production из README относится к MySQL, его не переносим на PG. [Версии и поставка](https://github.com/dgudgh/ClusterGuard-HA/blob/0151614b86c69ba4af2605a7ebb3fb25d121251c/README.md).

### 33. Orochi DB / howlerops

[Разбор исходников](orochi-db/README.ru.md).

**Ревизия:** [38f02286](https://github.com/howlerops/orochi-db/tree/38f0228648b344829ce62b0a27286fe1067d66f2). HTAP PG-extension, собственный C Raft и transaction-submit/commit interfaces. **Ключевое ограничение:** Makefile выбирает полную интеграцию только при `RAFT_INTEGRATION`; по умолчанию `raft_stubs.c` возвращает success/leader без настоящего consensus. [Выбор сборки](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59), [stubs](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_stubs.c), [integration code](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c).

**Значимость:** прототип embedding/transaction coordination и пример расхождения README со стандартной сборкой. **Не подтверждено:** работоспособность варианта с флагом, полный distributed apply, recovery или Raft-передача native WAL. Указанная в README Apache-2.0 оставлена pending license file; production-зрелость и модель не установлены.


## Семейства и инфраструктурные копии

- **pgElephant:** [RAM](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/README.md) включает pgraft/ramd/ramctrl; ramd отдельно настраивает native synchronous replication. [antioff/pgraft](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go) — родственная копия той же архитектуры; вложенный код имеет [MIT license](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/LICENSE). Различия коммитов значимы; выводы о конкретном apply guard между копиями не переносятся.
- **HyperionDB/pg_replica:** [armantarkhanian/pg-raft](https://github.com/armantarkhanian/pg-raft) — fork/поставка этой семьи, не WAL-Raft `dirac/pg-raft`. [Описание image](https://hub.docker.com/r/armantarkhanian/pg-raft).
- **Patroni:** [Canonical watcher](https://github.com/canonical/postgresql-watcher-operator) и deployment-репозитории с Patroni/etcd — упаковка/инфраструктура, а не независимые реализации consensus engine. Платная поддержка дистрибутива не меняет объект консенсуса.
- **Patroni-совместимые линии:** [Metatroni](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/README.rst) расширяет Patroni для MySQL, сохраняя PG/DCS. [Negroni](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/README.md) — Rust-реализация интерфейсов Patroni; фактически подключены etcd3/Kubernetes. README одновременно перечисляет embedded OpenRaft и относит его к будущему этапу; код содержит пустой feature `raft`, но не Raft backend. [Проверка кода](https://github.com/jcfdeb/negroni/blob/24bbeee7a2fa5b99cc44dafcb6b3065f2d4946dc/crates/negroni-dcs/src/lib.rs). Не считать завершённым собственным embedded Raft.
- **pgElephant control tools:** [pgControlPlane](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/README.md) описывает optional pgraft orchestration; отдельной проверенной WAL-Raft архитектуры этим не добавляет. [RALE](https://github.com/pgElephant/rale/blob/ca08d06723dd29614f4cf589641339dc35f7af32/README.md) — самостоятельная coordination/KV библиотека; её имя в suite не доказывает ещё одну реализацию репликации PG.

## Кандидаты, планы и недостаточно подтверждённые заявления

| Кандидат | Что установлено | Что отсутствует для включения как завершённого решения |
| --- | --- | --- |
| **OrioleDB**, [a9c794eb](https://github.com/orioledb/orioledb/tree/a9c794eb2e9a9dad11af52807b7fead8d3dea14e) | Публичный storage engine; Apache-2.0 OR PostgreSQL. README говорит о row-level WAL, оптимизированном для Raft. [Источник](https://github.com/orioledb/orioledb/blob/a9c794eb2e9a9dad11af52807b7fead8d3dea14e/README.md). | Это описание пригодности архитектуры, не доказательство поставляемого Raft replication engine. Нужен конкретный путь proposal/commit/apply и ветка реализации. |
| **Omnigres**, [4f03ed48](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371) | Публичный Apache-2.0 проект. Встречено заявление о native Raft clustering в [обсуждении](https://www.reddit.com/r/PostgreSQL/comments/1nfi579/). | В проверенных main code search, перечне веток и поиске issues/PR не найден подтверждающий компонент. Отсутствие результата не доказывает отсутствие закрытой/неопубликованной работы. |
| **KingbaseES V9 / Kingbase** | На сайте вендора есть [заявление о встроенной Raft replication](https://www.kingbase.com.cn/explore/tech-blog/%E7%9C%81%E7%BA%A7%E9%87%91%E8%9E%8D%E6%A0%B8%E5%BF%83%E7%B3%BB%E7%BB%9F%EF%BC%9A%E5%88%86%E5%B8%83%E5%BC%8F%E6%95%B0%E6%8D%AE%E5%BA%93%E8%BF%81%E7%A7%BB%E5%85%A8%E9%93%BE%E8%B7%AF%E5%AE%9E%E8%B7%B5/). | Техническая спецификация, точный компонент, отношение к PG engine/WAL и лицензия реализации не установлены. Другие материалы вендора говорят «Raft или Paxos»; классификация предварительная. |
| **pgex / szuwgh**, [c9c82776](https://github.com/szuwgh/pgex/tree/c9c82776194da0b2db028e448f48c1c91734fd0f) | В проверенном дереве только README с обещанием distributed PG + Raft. | Кода реализации нет. Поисковое имя не считается реализованным решением. |
| **AlohaDB**, [8d197508](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115) | PG fork содержит Raft-файлы и GUC. [README](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#names-in-alohadb-21-and-upgrading-from-20x) прямо говорит: `replication_mode=raft` и `raft_*` пока не действуют, нет elections/failover/commit quorum. | Не считать наличие GUC или комментария «persistent state» в shared memory законченной crash-safe WAL-Raft интеграцией. |
| **pg-ha-orchestrator / evansuslovich**, [dd8e3451](https://github.com/evansuslovich/pg-ha-orchestrator/tree/dd8e34518f24e116d291629c0c5443262bb8a4c0) | Собственный Go Raft над integer FSM; [README](https://github.com/evansuslovich/pg-ha-orchestrator/blob/dd8e34518f24e116d291629c0c5443262bb8a4c0/README.md) прямо относит всю PG-интеграцию к будущей работе. | Реализации части Raft недостаточно для включения как действующей PG-интеграции. |
| **Built-in Raft proposal** | Публичное предложение 2025-04-14 и обсуждение. [Тред](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark). | Обсуждение не является релизом native Raft. [Патч внешнего выбора timeline](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577%40yandex-team.ru) — отдельная предпосылка интеграции, не весь Raft. |

## Смежные архитектуры: не считать обычным Raft для PG

| Решение | Основание отдельной классификации |
| --- | --- |
| **Neon / Databricks Lakebase** | PG compute и WAL safekeepers; вендор прямо называет quorum Paxos-based. Близок для изучения WAL durability, но не Raft. [Источник](https://neon.com/blog/turning-off-fpw-for-faster-writes). |
| **PolarDB, исторический shared-nothing X-Paxos** | Отдельный consensus log хранит позиции WAL; native streaming переносит payload. Не подменяет Parallel-RAFT коммерческого storage. [Описание](https://raw.githubusercontent.com/csudata/PolarDB-for-PostgreSQL.old/master/doc/polardb/ha_paxos.md). |
| **openGauss DCF / производные** | Документация определяет DCF как Paxos-based. Нельзя объявлять все GaussDB/MogDB/Vastbase реализации Raft по общему происхождению. [DCF](https://docs.opengauss.org/en/docs/5.0.0/docs/AboutopenGauss/dcf.html). |
| **MogDB DCF** | Введение упоминает Paxos и Raft, но раздел Architecture прямо называет algorithm modules Multi-Paxos-based. Это требует уточнения протокола по версии/коду; не считаем упоминание Raft доказательством отдельной Raft-поставки. [Документация 5.0](https://docs.mogdb.io/en/mogdb/v5.0/high-available-dcf/). |
| **Postgres Pro multimaster** | Согласование результата транзакции через Paxos и logical replication. Отличается от BiHA. [Enterprise 18](https://postgrespro.ru/docs/enterprise/18/multimaster?lang=en). |
| **Multigres**, [9d411980](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9) | Apache-2.0, early development по README; собственный generalized-consensus подход к PG HA. Это конкретный соседний проект, не подтверждённая textbook Raft integration. [Код](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/README.md), [описание HA](https://multigres.com/blog/high-availability-from-first-principles). |
| **Cabinet**, [adc4bfea](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e) | MIT, исследовательский weighted-consensus алгоритм и benchmark framework с PostgreSQL/TPC-C и Raft baseline. Не готовая репликация всего PG WAL. [Статья](https://arxiv.org/html/2503.08914v1), [код](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/README.md). |
| **YugabyteDB; CockroachDB; WaterbugDB и производные; Egres; OmniKV; memdb; distsql; QRDB** | Собственные storage engines либо SQLite; часть переиспользует PG SQL layer, часть только PG wire/parser. Их подробный анализ относится к [другим СУБД](../other-databases/README.ru.md); это не список готовых расширений native PG WAL. [YugabyteDB](https://github.com/yugabyte/yugabyte-db), [WaterbugDB](https://github.com/eatonphil/waterbugdb), [остальные кандидаты](search-log.ru.md#решения-для-второго-направления). |

## Исторические приоритеты discovery-этапа

Актуальная очередь всего корпуса — в [приоритетах изучения](study-priorities.ru.md); ниже сохранён план discovery-этапа.

1. **dirac/pg-raft:** физический WAL, ledger, два режима ожидания, replay gate и recovery.
2. **ShardPG и quan-postgres-db:** прямые WAL/PartWAL эксперименты; восстановить текущую карту логов и проверить заявленные ограничения до выводов о пригодности.
3. **PGD 6.4:** Raft commit decision отдельно от replication payload; reconciliation и commit scopes.
4. **BiHA и PolarDB Enterprise:** native HA и consensus storage; отделить подтверждённое от недоступных внутренностей.
5. **ProtectDB:** consensus commands до deterministic execution в доработанном PG.
6. **pg_broker и libraft:** PG-backed Raft log; атомарность apply/progress и границы локальной durability.
7. **pg-agent-rs, pg-ha, HyperionDB, ClusterGuard HA:** различия управляющих протоколов, fencing и защиты ACK.
8. **pgbattery, PgFacade и proxy-проекты:** client/session failover и неизвестный исход запроса.
9. **pgElephant/pgraft и Orochi:** ограниченный API, build flags/stubs, persistence и границы реализации.

**Открытые сведения не позволяют заключить, что найден готовый и независимо проверенный универсальный Raft для vanilla PostgreSQL.** Найдены реализации с разными объектами консенсуса, коммерчески документированные механизмы и незавершённые прототипы. Проверки каждой конкретной гарантии — следующий этап.

## Внедрение в приложении

Используйте [пример склада](warehouse-example.ru.md) для сравнения новых систем и миграций по [вопросу 7](analysis-questions.ru.md). В каждом досье указаны доступные шаги и пробелы:

- [Синхронная репликация PostgreSQL](postgresql-synchronous-replication/adoption.ru.md)
- [Patroni с Raft](patroni-raft/adoption.ru.md)
- [pg_auto_failover](pg-auto-failover/adoption.ru.md)
- [BiHA](biha/adoption.ru.md)
- [Neon Safekeepers](neon-safekeepers/adoption.ru.md)
- [PolarDB X-Paxos](polardb-x-paxos/adoption.ru.md)
- [dirac/pg-raft](dirac-pg-raft/adoption.ru.md)
- [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/adoption.ru.md)
- [pgElephant/pgraft](pgelephant-pgraft/adoption.ru.md)
