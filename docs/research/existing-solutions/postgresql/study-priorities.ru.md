# Приоритеты изучения решений Raft для PostgreSQL

[English](study-priorities.md) | Русский

2026-12-18. Рабочая очередь по **ценности для проектирования PGiraffe**. Учтены все 58 досье/59 checkout из [manifest](source-manifest.json), включая аналоги, форки и исключения, плюс документальные продукты и заявления из общего индекса. Это приоритет исследования, а степень доказанности механизмов указана отдельно в [перепроверке](architecture-recheck.ru.md). Оценки относятся к изученным ревизиям и версиям; состояние новых upstream versions здесь не проверялось.

## Как читать приоритеты

Порядок определяется близостью к нашим вопросам, добавочной ценностью после предыдущих проектов и возможностью проверить решение по доступным материалам. Сложность определяет объём первого чтения, но сама по себе не уменьшает архитектурную значимость. Основные вопросы: авторитетная история и WAL; устойчивый ACK; фиксация кворумом и публикация; выборы и допуск по данным; fencing/rejoin; snapshot/bootstrap/membership; чтения и неизвестный исход запроса.

Группы P1→P7 идут по убыванию текущей потребности в дальнейшем углублении. В P1–P5 строки тоже упорядочены; близкие позиции можно менять по текущему вопросу. Язык относится к изучаемому компоненту интеграции, включая native hooks; размер включённых исходников PG/UI не учитывается. Язык — самостоятельный фильтр планирования; оценка полезности не зависит от предполагаемого владения языком читателем. Наличие библиотеки, свежего commit или длинного досье само по себе приоритет не повышает.

[Сравнение архитектур](architecture-comparison.ru.md) объясняет семейства; [coverage](deep-coverage.ru.md) и [источники](source-manifest.json) фиксируют пределы. Начинать с готового досье, затем дочитывать модули конкретного открытого вопроса.

## P1. Базовые архитектуры — читать первыми

Пять приоритетных проектов раскрывают связь консенсуса с WAL/PartWAL, metadata и HA. ShardPG включён за прямой Raft/PG стык; его многогрупповую сложность ограничиваем выбором модулей. Neon и open PolarDB — Paxos-подобные аналоги, не vanilla Raft.

| № | Проект / язык | Что извлечь | Ограничение / условие углубления |
|---|---|---|---|
| 1 | [dirac/pg-raft](dirac-pg-raft/architecture-analysis.ru.md) — C++ / C | Прямая связка WAL→Raft ledger→committed WAL. Сравнить fsync и sync_rep, независимое начало term и границу replay. | Первым разобрать запись и restart; условия синхронизации, спекулятивные страницы и физическое восстановление ещё требуют проверки. |
| 2 | [ShardPG / pg_partdist](shardpg/architecture-analysis.ru.md) — C / SQL | PartWAL/RDL, устойчивые подтверждения физических данных, native PREPARE/verdicts, поэтапный baseline и допуск узла. | Сначала читать WAL/RDL, durable ACK и baseline; затем native 2PC и несколько групп. Transport/concurrency разобраны не полностью. |
| 3 | [Neon safekeepers](neon-safekeepers/architecture-analysis.ru.md) — Rust / C | Байты WAL и метаданные term/history на хранителях, не исполняющих SQL. Проследить устойчивый ACK, feedback в PG и восстановление выбранной истории. | Paxos-подобный аналог. Ограничение выдачи WAL не доказывает публикацию pageserver; compute, удержание истории и смена состава разобраны частично. |
| 4 | [PolarDB open X-Paxos](polardb-x-paxos/architecture-analysis.ru.md) — C / C++ | Штатный WAL плюс журнал позиций консенсуса; связь physical flush с ACK дескриптора и core XLogFlush/recovery. | Отделять от закрытого Parallel-RAFT. Известная проблема fsync метаданных и особые режимы требуют собственной проверки. |
| 5 | [Patroni](patroni-raft/architecture-analysis.ru.md) — Python | Управляющий консенсус и штатный SyncRep: пересечение множеств ACK/выборов, переходы quorum policy, догон истории до ослабления правила. | Приоритет относится к HA/quorum. Raft DCS помечен [deprecated](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/ENVIRONMENT.rst#L139-L145) в изученной документации; вывод PySyncObj0.3.8 ограничен этой версией. |

## P2. Ключевые специализированные механизмы

Выбирать строку по текущей задаче: distributed verdict/bootstrap, quorum transitions, atomic apply или enforcement. После сравнения базовых архитектур цель здесь — извлечь конкретный контракт нужного механизма.

| № | Проект / язык | Что извлечь | Ограничение / условие углубления |
|---|---|---|---|
| 6 | [Multigres](multigres/architecture-analysis.ru.md) — Go / SQL | Устойчивые promises, outgoing/Both/incoming policy, proposal/decision и повторное подтверждение незавершённого перехода. | Собственный протокол. Нужен для смены quorum policy; свойства Figure 2 не переносятся автоматически. |
| 7 | [pg_broker](pg-broker/architecture-analysis.ru.md) — Rust / SQL | Эффект, applied LogId и результат в одной транзакции; эпохи владельца и подтверждённый SQL COMMIT до storage callback. | Локальный адаптер, полного распределённого runtime нет. Извлечь контракт, не приписывая репликацию всей PG. |
| 8 | [pgbattery](pgbattery/architecture-analysis.ru.md) — Rust / SQL | Пересечение хранителей WAL и участников выборов при фиксированном составе, sync↔async, lease/hold-down и gateway при failover. | Async fallback меняет RPO; открытие записи, сохранение полномочий и попытка отзыва backends — разные гарантии. |
| 9 | [seraphico/pg-ha](seraphico-pg-ha/architecture-analysis.ru.md) — Rust / SQL | Pending policy→reload/readback→flush mark/catch-up; порядок действий до признания synchronous set действующим. | Полезен для машины переходов; раздельные FSM/progress files требуют согласования после restart. |
| 10 | [ClusterGuard-HA](clusterguard-ha/architecture-analysis.ru.md) — Go | Барьер чтения control state, fence→verify→authorize→promote, журналирование частичных исходов и fallback восстановления. | Своевременность агента и последний измеренный LSN не заменяют доказательство сохранности last-ACK history и остановки старого PG. |
| 11 | [pg-agent-rs](pg-agent-rs/architecture-analysis.ru.md) — Rust / SQL | Остановка walreceiver, стабильные позиции перед lease CAS, сохранение owner/FSM и действия RoleExecutor. | Проверять поддерживаемую topology/ANY1 intersection, ошибки stop и двухшаговую установку snapshot. |

## P3. Альтернативы и дополнительные интеграционные пути

Поднимать в P2, когда выбран соответствующий command/decision/control/proxy путь либо возник конкретный bootstrap/client вопрос. Ограничения реализации не отменяют ценности архитектурной альтернативы.

| № | Проект / язык | Что извлечь | Ограничение / условие углубления |
|---|---|---|---|
| 12 | [ProtectDB](protectdb/architecture-analysis.ru.md) — C++ / C / SQL | Альтернатива physical WAL: согласование SQL batches до исполнения, детерминированные workers и локальный WAL. | Углублять при выборе репликации команд. Отсутствующие исходники apply ledger блокируют вывод об атомарном SQL recovery. |
| 13 | [Orochi DB](orochi-db/architecture-analysis.ru.md) — C / SQL | Журнал решений транзакций и native prepared participants: отделить устойчивый verdict от participant COMMIT. | Default stubs, разорванный worker/backend/RPC и fail-open: разбор необходимых предпосылок, не готовый пример 2PC. |
| 14 | [Stolon](stolon/architecture-analysis.ru.md) — Go | Другой control/data split: desired generations, старые/новые synchronous sets, keeper и proxy. | После Patroni: добавочная ценность в reconciliation; полный restart/rejoin и отзыв direct clients разобраны частично. |
| 15 | [HyperionDB / pg_replica](hyperiondb/architecture-analysis.ru.md) — Rust / shell | Штатный PG через extension/control state, rejoin и watchdog scripts; порядок restart/control/data. | Скрипты имеют ошибки stop/poll/start; конфигурация deployment и внешняя обработка результата разобраны не полностью. |
| 16 | [VALKV-LABS/pgcluster](valkv-pgcluster/architecture-analysis.ru.md) — Rust / SQL | SyncStrict опрашивает всех возможных ACK holders; promote до SetPrimary и отдельный watchdog агента. | Сравнить цену доступности; FSM только в памяти после compaction и ошибки probe/stop ограничивают применимость примера. |
| 17 | [dreamoutbox/postgresql-raft-extension](dreamoutbox-pg-raft/architecture-analysis.ru.md) — C / shell | PG worker и файловый control PRIMARY, решение текущего term до promotion, настройка quorum sync. | Для вопроса extension feasibility. Persistence/config/fence errors и TLI ranking не доказывают общую safety. |
| 18 | [DB Branch](db-branch/architecture-analysis.ru.md) — Go | Передача образа→повторная проверка receipt→catalog AddReplica; отделение catalog consensus от копирования данных. | Читать для bootstrap. Согласованность/устойчивость физического образа и допуск к обслуживанию ещё требуют проверки. |
| 19 | [pgElephant/pgraft](pgelephant-pgraft/architecture-analysis.ru.md) — Go / C | etcd Ready→durable adapter→Go/C handoff→KV apply; контракт callback, Advance и содержимое snapshot. | Реплицируется KV, не произвольный SQL. Есть разборы и воспроизведения ошибок; startup/apply recovery неполны. |
| 20 | [quan-postgres-db](quan-postgres-db/architecture-analysis.ru.md) — Rust / Go | Rust WAL-прототип с подачей из архива и отдельная Go file-WAL line; receipt/commit/apply и suffix matching. | Связанный SQL commit gate не установлен. Читать нужный модуль; Go reopen PASS не подтверждает Rust/PG consensus. |
| 21 | [Shahrah](shahrah/architecture-analysis.ru.md) — Rust | Репликация routing metadata, topology snapshots, сообщения о relocation и инвалидация cache. | Приоритет при выборе proxy/sharding; control authority не удостоверяет SQL relocation/transaction outcome. |
| 22 | [PgVisor](pgvisor/architecture-analysis.ru.md) — Rust | Фактический исполняемый путь, повтор write после lost reply и игнорирование ошибки stop перед очисткой PGDATA. | Действуют HTTP elections, Raft components не подключены. Извлечь client/fencing failure schedules. |

## P4. Форки — читать delta после parent

Оценивать изменения относительно уже прочитанного parent. Сам статус fork приоритета не задаёт: конкретная delta поднимается к вопросу parent, который она меняет. У каждого fork собственный pin; выводы между ними автоматически не переносятся.

| № | Проект / язык | Что извлечь | Ограничение / условие углубления |
|---|---|---|---|
| 23 | [Metatroni](metatroni/architecture-analysis.ru.md) — Python | Отличия от Patroni: прежние quorum/readiness guards и отсутствие новых catch-up условий. | Читать после parent по конкретному переходу; полный повтор общего кода малополезен. |
| 24 | [armantarkhanian/pg-raft](hyperiondb-fork/architecture-analysis.ru.md) — Rust / shell | Отличия от HyperionDB: supervisor, watchdog и rejoin scripts при совпадающем control store. | Не путать с dirac. Совпадение store не доказывает одинаковый lifecycle и перенос всех исправлений. |
| 25 | [antioff/pgraft](antioff-pgraft/architecture-analysis.ru.md) — Go / C | Историческая передача Go/C и отличие от standalone pgraft; проверка сборки, производителя и потребителя очереди. | Commit-to-SQL bridge отсутствует в закреплённой версии. Углублять ради конкретной delta или нового связанного пути. |

## P5. Диагностические примеры и ограниченные прототипы

Использовать существующие разборы как checklist отказов и adapter contracts. Новый полный аудит начинать при появлении специфичного вопроса или новой связанной реализации.

| № | Проект / язык | Что извлечь | Ограничение / условие углубления |
|---|---|---|---|
| 26 | [Geryon](geryon/architecture-analysis.ru.md) — Go | Различить принятие proposal, quorum commit и успешный apply; реальные vote/suffix restart counterexamples. | Proxy control, не PG data consensus. Полезен для списка fault tests после основных моделей. |
| 27 | [PgFacade](pgfacade/architecture-analysis.ru.md) — Java | Control metadata, применение префикса, замена конфликтующего хвоста, snapshot chunks и внешние эффекты orchestration. | Состояние в памяти и найденные protocol gaps; изучать конкретные failures, не считать готовой PG-Raft архитектурой. |
| 28 | [MasahikoSawada/pg_raft](masahiko-sawada-pg-raft/architecture-analysis.ru.md) — C | Worker с подключением к БД, libpq/shared queue и каталог как локальное хранилище; ошибка native tuple update. | Исторический незавершённый append/proposal; vote column не заменяется. Для extension/ACK checklist. |
| 29 | [pgElephant/RAM](pgelephant-ram/architecture-analysis.ru.md) — C / Go | Bundled engine versus standalone, vote versus leader ID, quorum daemon versus допуск по данным. | MemoryStorage и незавершённая трасса конечного PG action. Поднимать при выборе ramd-like controller. |
| 30 | [RaftWithPostgresAsStore](raft-with-postgres-as-store/architecture-analysis.ru.md) — Go | SQL storage adapter и точный HashiCorp StableStore contract на байтовой идентичности кандидата. | Найдены несовместимости адаптера. Читать для проверки собственного adapter, не как репликацию всей PG. |
| 31 | [libraft PostgreSQL adapter](libraft-postgresql/architecture-analysis.ru.md) — Haskell / SQL | Условие current-term commit, порядок SQL log rows и композиция локального хранилища/FSM. | Историческая библиотека; enclosing transaction/FSM lifecycle частичен. Класс PG-backed storage уже представлен выше; читать для конкретного adapter/protocol вопроса. |
| 32 | [euforia/sql-raft](sql-raft/architecture-analysis.ru.md) — Go | События роли→действия ресурса, timer retry, повторное использование PGDATA и отдельная control FSM. | Точная историческая dependency не установлена; нет полного admission/repair proof. |
| 33 | [vontikov/pgcluster](vontikov-pgcluster/architecture-analysis.ru.md) — Go | Потеря external lease/session при живом PG; promotion/control publication и follow/base copy. | После современных HA examples: backup/retry lifecycle частичен, контракт внешнего сервера не установлен. |
| 34 | [Hanzo SQLHA](hanzo-sqlha/architecture-analysis.ru.md) — Go / SQL | External Kine CAS, поиск кандидатов в реальном main, fence row и полномочия gateway. | В main нет candidate provider; default strict mode отказывает. Внешний server protocol/dependencies ограничивают анализ. |
| 35 | [Gorgona GFM](gorgona/architecture-analysis.ru.md) — Python / shell | Собственный epoch/timing protocol и отличие попытки stop от признака fenced. | Нет replicated Raft log. Ограниченный отрицательный HA-пример; доказательство собственного протокола отдельно. |
| 36 | [pgElephant/pgControlPlane](pg-control-plane/architecture-analysis.ru.md) — Go | Выбранный сборкой executable versus prototype, роль в каталоге versus завершённое действие PG. | Выбранный reconciler не компилируется, demote — заглушка, собственного Raft нет. Возвращаться при изменении этой границы. |
| 37 | [pg_leader](pg-leader/architecture-analysis.ru.md) — C | Минимальная election/shared-memory/socket integration и отличие leader variable от PG promotion. | Нет data log/apply/promote и durable vote. Низкая добавочная ценность для основного дизайна. |
| 38 | [AlohaDB Raft prototype](alohadb/architecture-analysis.ru.md) — C | Идеи native WAL metadata/term map, проверка initialization/tick/waiter wiring. | Рабочий Raft path не подключён; вывод относится к prototype, не ко всем функциям AlohaDB. |
| 39 | [raft-postgres-wrapper](raft-postgres-wrapper/architecture-analysis.ru.md) — Python | Минимальный пример ошибочного ACK counting, SQL effect только на leader и cursor до effect. | Состояние в памяти, replicated PG FSM нет. Сохранить готовые lessons/tests; далее читать по конкретному failure. |

## P6. Смежные компоненты — по условию

Это 5 записей реестра, полезных для отдельного слоя или исторического сравнения. Они не добавляют пять работающих PG-Raft engines.

| Проект | Когда читать / почему ниже основной очереди |
|---|---|
| [OrioleDB](orioledb/README.ru.md) | Row-level WAL/storage substrate; читать при выборе representation или интеграции именно с OrioleDB. Поставляемый Raft engine не установлен. |
| [CyanPandas/ShardPG](cyanpandas-shardpg/README.ru.md) | История PartWAL; возвращаться за конкретной delta после нового ShardPG. Remotes gitlinks не восстановлены. |
| [Canonical watcher](canonical-watcher/README.ru.md) | Witness packaging/deployment после Patroni; wrapper не устанавливает протокол и exact internal version. |
| [RALE](rale/README.ru.md) | Standalone coordination/log library; читать только для собственного control substrate. PG adapter не установлен. |
| [Cabinet](cabinet/README.ru.md) | Weighted-consensus benchmark; нужен при исследовании weighted quorum/performance methodology. Не native PG WAL replication. |

## P7. Отложено: нет релевантного работающего PG-Raft пути

Эти 13 записей сохранены для полноты и предотвращения повторного поиска. Граница относится к изученному source scope; это не оценка всех функций продукта. Внутри этого сегмента порядок чтения не задаётся: сначала требуется релевантная реализация.

| Запись | Причина / условие возвращения |
|---|---|
| [Negroni](negroni/README.ru.md) | В pin нет wired Raft backend; возвращаться при появлении реализации. |
| [Omnigres](omnigres/README.ru.md) | Публичный Raft module не установлен; нужны конкретный source/component и путь запуска. |
| [pg-ha-orchestrator](pg-ha-orchestrator/README.ru.md) | Integer-FSM Raft, PG integration в планах; возвращаться после появления PG path. |
| [mha4rdb](mha4rdb/README.ru.md) | Design-only с недоступным Vastbase engine; нужен конкретный доступный компонент. |
| [pgex](pgex/README.ru.md) | README-only plan; кода реализации нет в изученном дереве. |
| [dcdr](dcdr/README.ru.md) | Изученный FSM — SQLite; отправить в другой research track при необходимости. |
| [Lapidus](lapidus/README.ru.md) | CDC consumer; не реализует consensus. |
| [Diplomat](diplomat/README.ru.md) | Consul HTTP client; не PG consensus integration. |
| [TurboDB](turbodb/README.ru.md) | PG client/ORM path; consensus не установлен. |
| [SRAFT](sraft/README.ru.md) | Firmware consensus; PostgreSQL лишь telemetry sink. |
| [Cauchy](cauchy/README.ru.md) | CRDT, не Raft; PG adapter не установлен. |
| [raftlab-nestjs-sequelize-pg](raftlab-nestjs/README.ru.md) | CRUD/name match; протокол consensus не установлен. |
| [vec-h](vec-h/README.ru.md) | GPU RAFT/ANN: совпадение названия с consensus algorithm. |

## V. Параллельная очередь документальных решений

Концептуальная значимость может быть высокой, но внутренний source не представлен. Здесь приоритет определяет очередность чтения документации/формирования вопросов вендору, а не code checkout. PgDog — оставшееся 58-е досье; CE и Helm считаются одной границей EE engine. Остальные четыре продукта описаны в discovery inventory, вне 59 source checkout.

| Порядок | Решение | Ценный вопрос | Граница |
|---|---|---|---|
| V1 | [BiHA / Postgres Pro](../biha.md) | Native streaming/SyncRep, data eligibility, membership, bootstrap и клиент/Proxima при failover | Изучены публичные материалы Enterprise 18; внутренние ACK/restart/fencing contracts по source не проверены. |
| V2 | [PGD / EDB](closed-implementation-boundaries.ru.md) | Raft transaction verdict + logical replication/internal 2PC, reconciliation, durable/visible commit scopes | Изучена 6.4; нельзя выводить WAL-entry consensus или внутренний adapter из документации. |
| V3 | [PolarDB Enterprise Parallel-RAFT](closed-implementation-boundaries.ru.md) | Consensus в distributed storage под PG compute | Это отдельный закрытый компонент; open X-Paxos не раскрывает его устройство. |
| V4 | [PgDog EE и public packaging](pgdog/README.ru.md) | Proxy/control consensus, клиентский failover и граница session/outcome | Public CE/chart не раскрывают EE engine. Читать известные ограничения; углублять при доступном коде/спецификации. |
| V5 | [HighGo HA](closed-implementation-boundaries.ru.md) | External Raft KV + native streaming/VIP: разделение authority/data | Не установлены exact component/version и внутренние гарантии; публичных сведений меньше. |

## Остальные указатели исходного индекса

- **KingbaseES V9:** [заявление вендора](README.ru.md#кандидаты-планы-и-недостаточно-подтверждённые-заявления) остаётся предварительным. Сначала установить компонент/версию/протокол; отдельная code-reading очередь пока не обоснована.
- **Built-in Raft proposal и external timeline patch:** [upstream обсуждения](README.ru.md#кандидаты-планы-и-недостаточно-подтверждённые-заявления) — отдельная дорожка предпосылок PGiraffe. Сверять API/promote/timeline proposals с выбранным дизайном; не считать обсуждение выпущенным engine.
- **openGauss DCF, MogDB DCF, Postgres Pro multimaster:** [Paxos-подобные/смежные указатели](README.ru.md#смежные-архитектуры-не-считать-обычным-raft-для-pg). Следующий шаг — подтвердить exact protocol/component/version перед переносом в очередь source analysis; BiHA/multimaster и Raft/Paxos не объединять.
- **YugabyteDB, CockroachDB, WaterbugDB и производные, Egres, OmniKV, memdb, distsql, QRDB:** [второй research track](../other-databases/README.ru.md). Их архитектуры полезны для следующего сравнения СУБД/WAL-like engines; они не увеличивают число изученных native-PG integrations этого реестра.

## Как применять очередь

Первый цикл — пять P1 досье и параллельно документальные BiHA/PGD по конкретным вопросам. Результат: одна сравнительная таблица **объект истории → durable ACK → commitment/publication → candidate eligibility → fence/repair → bootstrap/membership** с источником и оставшимся вопросом в каждой ячейке. Затем выбрать нужный механизм P2. Такой маршрут использует существующий корпус и ограничивает количество одновременно открытых кодовых баз.

Язык — тег стоимости чтения. Для свежести отдельно проверять изменения consensus/integration-модуля, target PG, воспроизводимость сборки и исправления существенных проблем. Last commit всего fork/README не доказывает актуальность механизма. В этом проходе такой новый upstream freshness audit не выполнялся.

Пересматривать очередь при смене цели PGiraffe: command replication поднимает ProtectDB/Orochi/PGD, детальные distributed-group вопросы — углубление ShardPG/Multigres, proxy/client continuity — pgbattery/PgVisor/Shahrah/PgDog, alternative storage — OrioleDB и второй track. Новый доступный код или полученное недостающее доказательство также меняют приоритет. Наличие найденного дефекта само по себе не обнуляет исследовательскую ценность и не превращает реализацию в рекомендованную основу.

Контроль охвата: **39 углублённых досье (P1–P5) + 5 смежных (P6) + 13 отложенных (P7) + 1 PgDog (V4) = 58**, соответствуют 59 source checkout. Все 33 discovery profiles учтены в основной/документальной очереди. Неподтверждённые и other-engine указатели перечислены отдельно. Порядок — обоснованное исследовательское решение по текущим материалам; полнота/safety каждой системы остаётся ограниченной её досье.
