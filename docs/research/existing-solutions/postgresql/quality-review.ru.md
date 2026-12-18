# Перепроверка качества архитектурного корпуса

Последующая [содержательная перепроверка и исправления](architecture-recheck.ru.md).

**Исторический recheck перед deep pass.** Актуальные углублённые результаты и изменившиеся выводы: [checkpoint](research-progress.ru.md), [сравнение](architecture-comparison.ru.md). Сохранённые ниже статусы относятся к прежнему этапу.

[English](quality-review.md) | Русский

**2026-12-17. Вывод: получился полезный архитектурный атлас и первый разбор исходников, но не исчерпывающий набор глубоких досье.** Топология журналов и границы разных подходов раскрыты лучше, чем восстановление, смена состава и полная связь с SQL. Использовать для выбора направлений исследования уже можно; принимать архитектурное решение по одному этому корпусу рано.

## Что именно перепроверено

Прочитаны все 58 английских досье; проверены наличие русских пар и соответствие внешних source-ссылок. Выводы сопоставлены с общим сравнением, реестром 59 checkout и ограничениями из Raft Figure 2, §§5.4, 6–8. Повторно прочитаны выбранные критические пути 12 досье: dirac, ShardPG, ProtectDB, antioff, pg_broker, libraft, pgbattery, PgFacade, Orochi, Geryon, Neon и PolarDB. Дополнительно получены пять закреплённых файлов официального PG16 и точной зависимости Neon PG16; два исходных репозитория целиком не клонировались.

Это проверка всего документального корпуса с прицельной сверкой наиболее существенных утверждений. **Все исходные файлы 59 проектов заново не перечитывались; новый поиск полноты интернета не выполнялся.** Русские пары проверялись структурно и по изменённым смысловым фрагментам; это не полный литературный аудит перевода. Закрытые BiHA/PGD/HighGo/Parallel-RAFT остаются на уровне публичных материалов; их внутреннее устройство здесь не удостоверяется.

## Качество по техническим направлениям

| Направление | Оценка корпуса | Чего не хватает до полного досье |
| --- | --- | --- |
| Объект консенсуса и журналы | Раскрыто хорошо: WAL bytes, descriptors, SQL commands, decisions, control metadata, PG storage adapter различены. | Для position log — доказательство, какие bytes/history удостоверяет каждый ACK. |
| Реальная сборка и вызовы | Полезные проверки stubs, dead code и разных forks; исправлен antioff. | Полные callback/worker/process цепочки у Orochi, pgControlPlane и семейства pgraft. |
| Stable term/vote/log | Есть конкретные file/SQL/redb механизмы и разбор ошибок. | Полный restart, повреждённое состояние, потеря питания и все callback errors; внешние библиотеки не аудированы. |
| Выборы, matching, commit/apply | Есть сопоставление с конкретными правилами Figure 2 и контрпримеры. | Зависимые библиотеки преимущественно делегированы; асинхронные гонки и все роли не проверены. |
| Native PostgreSQL integration | Классы интеграции определены; добавлена трассировка SyncRep/flush. | Единая полная цепочка до recovery/MVCC/SQL для каждого серьёзного кандидата. |
| Snapshots, compaction, bootstrap | Хорошо разделены control snapshot, log snapshot и PGDATA. | Атомарная установка data+index+term+config, crash windows, retention и допуск узла. |
| Membership | Различены voters, data replicas и sync participants; есть отдельные transition paths. | Полные переходы/откаты под отказами: Patroni, pg-ha, pgbattery, ShardPG; learner catch-up отдельно. |
| Fencing, promotion, rejoin | Конкретные stop/promote/rewind вызовы и порядок раскрыты частично. | Недоступный старый primary, зависание host/worker, direct clients, stop failure и restart частично выполненного действия. |
| Чтения и клиенты | Control read barrier отделён от SQL; pgbattery даёт полезный разбор сессий. | SQL snapshot/authority контракт, неизвестный COMMIT, durable dedup и поведение конкретных драйверов для остальных. |
| Испытания | Сохранены реально выполненные проверки трёх проектов. | Нет end-to-end доказательства потери/сохранности SQL при failover, power loss, snapshot install и membership change. |

Краткость в основном выдержана: досье читаются как брифы. Однако повторяющиеся диапазоны `Q4/Q8–Q10/Q13–Q17` обозначают тематическую связь, **не ответы на каждый вопрос**. Отсутствие SQL ReadIndex у проекта про routing или telemetry — граница задачи, а не дефект. Для сложных кандидатов нужен отдельный подробный trace с кратким выводом в README, а не расширение каждого исключения до большой статьи.

## Существенные исправления этого прохода

1. **Исправлено смешение физических изменений и MVCC.** Обычный синхронный COMMIT primary ждёт до удаления транзакции из ProcArray. Нельзя автоматически объявлять её видимой другим сессиям во время ожидания. Отмена/настройки, restart и replay standby разобраны отдельно. Исправлены шесть пар досье и общий comparison. [Подробная трассировка и таблица native PG mechanisms](pg-integration-boundaries.ru.md).
2. **Antioff:** установлен несвязанный commit-to-SQL path: Go не вызывает enqueue, worker не разбирает apply queue, прямой SQL bridge не включён в `OBJS`. Исправлено имя SQL-функции. Сводка больше не представляет этот fork работающим примером command replication. [Досье](antioff-pgraft/README.ru.md).
3. **Neon:** прослежены quorum `commitLsn` → `ProcessStandbyReply` → `SyncRepReleaseWaiters`, настройка synthetic standby и порядок ProcArray в точном PG16 gitlink. Это закрывает часть прежнего пробела про native commit hook, сохраняя ограничения recovery/read. [Досье](neon-safekeepers/README.ru.md).
4. **PolarDB:** раскрыт обычный follower bytes/descriptor path: walreceiver fsync → published flush LSN → descriptor physical check → consensus-log flush → append response. Особые cache/mock/duplicate/leader paths ещё требуют полного доказательства. [Досье](polardb-x-paxos/README.ru.md).
5. **Pgbattery:** уточнено различие первоначального открытия записи и уже writable fast path. Для последнего существенны отдельные fence task/gateway checks. Это не воспроизведённый обход fencing. [Досье](pgbattery/README.ru.md).

В этом проходе новые кластеры и fault tests не запускались: исправления основаны на повторном чтении кода. Результаты прежних тестов не расширены до новых гарантий.

## Полнота каждого досье

**P** — архитектура и выбранные пути раскрыты, полный lifecycle/safety proof не завершён. **L** — прицельный/неполный разбор, wiring/fork/dependency не позволяют считать интеграционное досье полным. **B** — достаточно для установленной границы доступности/релевантности; полноценная PG Raft реализация в этих границах отсутствует или недоступна. Буквы оценивают глубину исследования, не качество продукта. Короткое исключение B не обязано превращаться в глубокий аудит постороннего движка.

Распределение: **28 P, 11 L, 19 B**. Это категории глубины, не число безопасных или работающих движков.

| Досье | Глубина | Главный пробел или установленная граница |
| --- | --- | --- |
| [dirac-pg-raft](dirac-pg-raft/README.ru.md) | P | Flush-настройки, repair страниц, прерванная установка |
| [shardpg](shardpg/README.ru.md) | P | Physical evidence каждого ACK, prepared outcomes, recovery проекций |
| [quan-postgres-db](quan-postgres-db/README.ru.md) | P | Границы Rust-прототипа установлены; Go-линия не исследована |
| [protectdb](protectdb/README.ru.md) | P | Атомарность effect/ledger, детерминизм SQL; нет DB snapshots |
| [masahiko-sawada-pg-raft](masahiko-sawada-pg-raft/README.ru.md) | L | Незавершённый append/apply, durable-before-response |
| [pgelephant-pgraft](pgelephant-pgraft/README.ru.md) | P | Завершение C apply/restart и полнота snapshots |
| [pg-broker](pg-broker/README.ru.md) | P | Контракты adapter раскрыты; нет полного runtime/FSM/install |
| [raft-with-postgres-as-store](raft-with-postgres-as-store/README.ru.md) | P | Нарушения storage раскрыты; нет полного snapshot/recovery |
| [libraft-postgresql](libraft-postgresql/README.ru.md) | P | Ошибка commit-index, порядок log и recovery apply/cache |
| [raft-postgres-wrapper](raft-postgres-wrapper/README.ru.md) | P | Volatile state и DAO только лидера; нет replicated PG FSM |
| [hyperiondb](hyperiondb/README.ru.md) | P | Data-history eligibility, fencing открытых сессий, watchdog |
| [dreamoutbox-pg-raft](dreamoutbox-pg-raft/README.ru.md) | P | Core-контрпримеры воспроизведены; PG failover не испытан |
| [pgbattery](pgbattery/README.ru.md) | P | Полная связь sync set/fence/gateway/lease, restart PG-redb |
| [seraphico-pg-ha](seraphico-pg-ha/README.ru.md) | P | Quorum transition machine и recovery multi-file install |
| [pgvisor](pgvisor/README.ru.md) | L | Активные HTTP-выборы отличаются от несвязанных Raft components |
| [pg-agent-rs](pg-agent-rs/README.ru.md) | P | Data eligibility, целевая топология ANY 1, подтверждение stop |
| [patroni-raft](patroni-raft/README.ru.md) | P | Полная quorum transition machine и закреплённый PySyncObj |
| [stolon](stolon/README.ru.md) | P | Смена sync set, fencing keeper/прямого доступа |
| [vontikov-pgcluster](vontikov-pgcluster/README.ru.md) | P | Потеря внешних полномочий, data eligibility, repair |
| [pgdog](pgdog/README.ru.md) | B | EE-протокол закрыт; chart показывает развёртывание |
| [shahrah](shahrah/README.ru.md) | P | Устойчивость metadata, атомарность routing/SQL |
| [valkv-pgcluster](valkv-pgcluster/README.ru.md) | P | Restart compacted FSM, promote/publication, agent fence |
| [pgfacade](pgfacade/README.ru.md) | P | Stable protocol state, полный prefix apply, recovery действий |
| [sql-raft](sql-raft/README.ru.md) | P | Role events раскрыты; нет доказанной admission/repair |
| [geryon](geryon/README.ru.md) | P | Proposal/commit, stable vote, политика apply errors |
| [clusterguard-ha](clusterguard-ha/README.ru.md) | P | Автоматический failover, restart частично выполненных планов |
| [orochi-db](orochi-db/README.ru.md) | P | Связь worker/backend, fail-open decisions, recovery 2PC |
| [pgelephant-ram](pgelephant-ram/README.ru.md) | L | Связь bundled engine/daemon, data и fencing |
| [antioff-pgraft](antioff-pgraft/README.ru.md) | L | В перепроверке установлен отсутствующий commit-to-SQL bridge |
| [metatroni](metatroni/README.ru.md) | L | Только прицельный fork delta; полные PG safety differences не раскрыты |
| [negroni](negroni/README.ru.md) | B | Пустой Raft feature; HA с внешним DCS — другая задача |
| [pg-control-plane](pg-control-plane/README.ru.md) | L | Разобрать executable/internal и prototype reconciler |
| [rale](rale/README.ru.md) | B | Отдельная coordination library; PG adapter не установлен |
| [orioledb](orioledb/README.ru.md) | B | Storage substrate; consensus engine в ревизии нет |
| [omnigres](omnigres/README.ru.md) | B | Публичный собираемый Raft module не найден |
| [pgex](pgex/README.ru.md) | B | Placeholder; реализации для аудита нет |
| [alohadb](alohadb/README.ru.md) | L | Core-прототип не связан; рабочего commit path нет |
| [pg-ha-orchestrator](pg-ha-orchestrator/README.ru.md) | B | Учебный integer FSM; PG integration только запланирован |
| [multigres](multigres/README.ru.md) | P | Собственный rule/promise protocol; полный transaction/policy recovery |
| [cabinet](cabinet/README.ru.md) | B | Weighted benchmark; доказательство своего протокола вне PG Raft |
| [cyanpandas-shardpg](cyanpandas-shardpg/README.ru.md) | B | PartWAL-предшественник; нет точных remotes gitlinks |
| [dcdr](dcdr/README.ru.md) | B | Конкретный FSM использует SQLite, не PostgreSQL |
| [lapidus](lapidus/README.ru.md) | B | CDC consumer, не consensus |
| [gorgona](gorgona/README.ru.md) | L | Собственный GFM; исключительность полномочий/durability не доказаны |
| [hanzo-sqlha](hanzo-sqlha/README.ru.md) | L | Внешняя Quasar dependency и полный PG lifecycle |
| [diplomat](diplomat/README.ru.md) | B | Consul HTTP client, не PG consensus adapter |
| [pg-leader](pg-leader/README.ru.md) | L | Volatile election-прототип, без PG promotion |
| [db-branch](db-branch/README.ru.md) | P | Эффекты catalog и сверка реальных base images |
| [turbodb](turbodb/README.ru.md) | B | Обычный PG client/ORM |
| [sraft](sraft/README.ru.md) | B | Firmware consensus; PG только сохраняет телеметрию |
| [vec-h](vec-h/README.ru.md) | B | Совпадение имени с GPU RAFT |
| [cauchy](cauchy/README.ru.md) | B | CRDT; Raft/PG adapter не установлен |
| [neon-safekeepers](neon-safekeepers/README.ru.md) | P | Native feedback прослежен; остаются recovery/read/membership |
| [polardb-x-paxos](polardb-x-paxos/README.ru.md) | P | Обычный bytes/descriptor path раскрыт; остаются особые режимы/restart |
| [hyperiondb-fork](hyperiondb-fork/README.ru.md) | L | Общий store подтверждён; полный supervisor delta не раскрыт |
| [canonical-watcher](canonical-watcher/README.ru.md) | B | Упаковка witness; точная версия Patroni не сопоставлена |
| [raftlab-nestjs](raftlab-nestjs/README.ru.md) | B | Совпадение имени; обычный CRUD |
| [mha4rdb](mha4rdb/README.ru.md) | B | Только дизайн; предполагаемая реализация Vastbase недоступна |

Машинный реестр: [quality-review.json](quality-review.json). Поле `targeted_source_recheck` явно показывает, чьи исходники повторно читались в этом проходе; отсутствие флага не отменяет предыдущий source review.

## Что исследовать дальше

1. **Полный physical-WAL reference trace:** dirac, Neon, PolarDB и ShardPG. Для каждого записать точный payload/позиции, positive ACK, persistence failure, restart, replay/publication, новую эпоху и repair. Результат — законченная цепочка, а не список найденных функций.
2. **Сохранность данных при смене полномочий:** Patroni, pg-ha, pgbattery, Multigres. Разобрать полный автомат смены sync set/rule и admission кандидата; показать пересечение data holders и допустимого выбора, включая снятие/добавление узла и старого лидера.
3. **Командная альтернатива и 2PC:** ProtectDB и Orochi. Проверить атомарность эффекта и applied progress, redelivery, prepared outcomes и state-complete bootstrap. Сначала устранить неопределённость реального wiring; SQL helper сам по себе не архитектура репликации.
4. **Различающие испытания:** snapshot/install crash, commit без ответа, cancellation/ослабленные настройки, checkpoint до quorum, whole-host pause, потеря majority и возврат старого primary. В каждом тесте заранее указать ожидаемую историю и наблюдаемый SQL outcome.

Для завершённого досье нужны: область применимости/сборка; payload и durable stores; точная цепочка normal ACK; failure/restart; election/current-term/matching/apply; native PG integration; snapshot/membership; fencing/client/read контракт; воспроизводимые проверки. Делегирование библиотеке допустимо, если точно указаны версия и adapter contract, а непроверенные свойства названы явно.

Проверки SHA, source ranges, локальных ссылок и двуязычных пар — контроль воспроизводимости. Они не доказывают истинность каждого вывода и корректность реализации. Итоги этой перепроверки записаны в [quality-review-checks.json](quality-review-checks.json). Коммиты и push не выполнялись.
