# dirac/pg-raft

[Бриф-досье: краткие технические ответы на все пять ключевых вопросов](analysis-brief.ru.md).

[Начать здесь: что это за проект, его цель, программы и путь данных](project-overview.ru.md).

[Архитектурные выводы для PGiraffe: полезные идеи, ограничения и открытые вопросы](design-takeaways.ru.md).

Модели использования: [пользовательский опыт](user-experience.ru.md) и [опыт развёртывания и администрирования](admin-experience.ru.md).

[План экспериментов: Figure 8, fsync / sync_rep и возврат старого primary](experiments.ru.md).

**Глубокая перепроверка, 2026-12-18:** Глубокая трасса различает fsync и sync_rep barriers и прослеживает ledger install/restart с needs_backup admission. Physical restore использует in-place rsync без explicit sync в copy path; repair speculative pages и interrupted restore остаются задачами fault tests.

**Перепроверка всех пяти вопросов, 2026-12-21:** [карта покрытия и оставшиеся проверки](architecture-analysis.ru.md#покрытие-пяти-analysis-questions). Уточнены клиентский failover, физический bootstrap и фиксированный состав; выполнены [шесть upstream cases и libpq-сценарий](experiments/lifecycle/README.ru.md).

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[Разбор commit barrier и репликации](commit-barrier-analysis.ru.md): [короткий ответ на вопрос №1](commit-barrier-analysis.ru.md#question-1), [ответ на вопрос №5](commit-barrier-analysis.ru.md#question-5), полная цепочка quorum → WAL → разрешение PG, native callers PG18.7 и результаты сборки/проверок.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dirac--pg-raft`. Исходники проекта не изменялись.

## Вывод и границы

Прямая интеграция физического WAL с собственным C++ Raft. Реплицируется не SQL: запись Raft описывает WAL-операцию и может нести диапазон байтов, не совпадающий с одним полным WAL record. Ledger объединяет метаданные записи и WAL payload; `raft/wal` — производная материализация принятого префикса. Это другая схема, чем предложение PGiraffe «один WAL record — одна запись».

```text
PostgreSQL pg_wal -> FUSE или патченные WAL hooks -> NodeWalTracker
                  -> Raft ledger (index, term, операция, WAL bytes)
                  -> quorum -> материализация raft/wal -> локальный WAL sender
                                                       -> standby WAL receiver/redo
```

## Persistence и правила Raft

- По умолчанию `leader_sync=false` и `follower_sync=false`: подтверждение возможно без устойчивого flush ledger. Фоновый sync слабее требования stable storage из Figure 2. Для сравнения durable quorum включать оба флага. Это вывод по настройкам, не воспроизведённая потеря. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)
- Term/vote записываются через проверяемый файл: временный файл, fsync, rename, sync каталога. `TermFile::vote` не разрешает другой голос в том же term и сохраняет состояние до изменения памяти. Эти данные отделены от заменяемого WAL. [src/raft/ledger.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963)
- RequestVote лексикографически сравнивает `(lastTerm,lastIndex)`. При избрании добавляется пустая запись текущего term. Для §5.4.2 не требуется сначала завершить promotion PostgreSQL ради term marker. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754)
- Append проверяет предшественника через ledger adapter; при включённом follower sync сохраняет данные перед success. Лидер учитывает собственный `durable_idx`, проверяет term кандидата на commit и применяет записи по порядку. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L900-L952) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274)
- Состав фиксирован настроенным списком серверов. Безопасной онлайн-реконфигурации в проверенных Raft/config-путях нет; `needs_backup` не исключает участника из голосования. [Обоснование](architecture-analysis.ru.md#membership).

## PostgreSQL и видимость

`async_publish` собирает диапазоны байтов. В стандартном `commit_wait="fsync"` callback `async_fsync` завершается после успешного обработчика Raft. Сетевое ожидание встроено в WAL flush. Primary к этому времени уже исполняет SQL и меняет shared pages; SQL из committed Raft entries повторно не исполняется. В режиме `sync_rep` callback flush может завершиться после локального append, а SQL commit ждёт в другом месте. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81)

При FUSE + `sync_rep` синтетическая standby передаёт committed progress нативной синхронной репликации. В config прямо отмечен cancellation bypass: локальный commit может стать видимым до кворума. Hook-вариант добавляет патч PG и непрерываемое ожидание запроса, но `synchronous_commit=local/off` позволяет пропустить патченный вызов. Перед обещанием защиты всех исходов необходимо проверить prepare/commit-prepared/abort-prepared и async-настройки. [src/base/config.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81) [src/pg_raft_wal/pg_raft_wal.c](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L176-L284) [патч](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L145-L163)

Committed application записывает WAL bytes до уведомления Node. `Node::on_applied` продвигает локальные senders по committed flush position. Получение consensus-репликой и replay PostgreSQL — разные этапы: непринятый payload можно не подавать на вход обычной standby. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1274) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L485)

## Promotion, repair, snapshots и клиент

Promotion ждёт получения и flush выбранного WAL локальной standby, устанавливает принятые history files, выполняет promote и ждёт фиксации новой истории. Перед открытием сервиса выполняется попытка checkpoint; её ошибка только логируется. Потеря лидерства переводит tracker в fenced и убивает PostgreSQL. Rejoin пересобирает `pg_wal` и запускает standby; при необходимости восстанавливает backup. [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

**Незакрытая обязанность repair:** пересборка WAL не устраняет расходящиеся relation pages. Для flush-gated режима проверить защиту всех permanent write paths. Для `sync_rep` сделать checkpoint после возврата локального flush, но до quorum; затем kill/rejoin и проверку строк, индексов, transaction status. Проверенный restart не вызывает `pg_rewind`; замена WAL не доказывает физического undo. Это выведенный сценарий отказа, не наблюдавшаяся порча. [src/node/node_wal_tracker.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L107-L204) [src/node/node.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849)

Snapshot transfer устанавливает ledger state совместно с отдельным физическим backup/restore. Compaction ограничен applied/checkpoint state; Raft snapshot не равен PostgreSQL checkpoint. Отдельно проверить прерванную установку и сохранение собственного vote. [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869) [src/raft/raft_server.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1310-L1385)

Прокси обрывает существующие bridges основного порта при смене primary. Открытая транзакция не мигрирует, произвольные SQL-повторы не дедуплицируются. Потерянный commit reply оставляет неизвестный исход. Барьер SQL ReadIndex, привязанный к запросу, в проверенных proxy/raft-путях не установлен. [src/proxy/proxy.cc](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L440-L457)

## Проверки и применимость

Первоначальный обзор был статическим. В последующем разборе commit barrier собраны PG18.7 и C++-компоненты: прошли 56 component cases и штатный трёхузловой тест во всех четырёх режимах. Power-loss tests и полный repair speculative PGDATA не выполнены; точная область проверок указана в новом разборе.

Для PGiraffe: Q1–Q10 получают сравнение с operation/payload ledger и отдельным current-term no-op; Q11/Q14 требуют доказательства repair страниц; Q15 — пример backup-plus-log installation; Q16/Q17 — разделение receipt, commitment и физического replay. Следующие различающие тесты: durable flags и потеря питания большинства; cancellation/settings bypass; checkpoint до quorum в `sync_rep`; повторные promotion без архива; чтения старого primary; прерванный snapshot install. Полная корректность протокола не удостоверена; динамическая смена состава в этой ревизии не реализована.

## Доступность и лицензия

- `dirac/pg-raft`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/LICENSE).
