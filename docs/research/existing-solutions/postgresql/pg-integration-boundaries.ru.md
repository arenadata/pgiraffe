# Границы нативного PostgreSQL при интеграции консенсуса

[English](pg-integration-boundaries.md) | Русский

**Содержательная перепроверка 2026-12-18:** [оценка глубины и исправления](architecture-recheck.ru.md), [по всем 58 досье](architecture-recheck-matrix.ru.md). Корпус полезен для сравнения конкретных путей; полный lifecycle и весь доступный source равномерно не закрыты.

**Deep update 2026-12-18:** [корневые проблемы](integration-problems.ru.md), [актуальный охват](deep-coverage.ru.md). Native source ordering сохранён; таблица интеграций обновлена по новым доказательствам.

Перепроверка исходников, 2026-12-17. Исправление обобщения из первого прохода: **физическое применение, устойчивый локальный commit, MVCC-видимость и успешный ответ клиенту — разные события**. См. [оценку качества корпуса](quality-review.ru.md).

## Обычный синхронный COMMIT на primary

Для обычной транзакции с WAL проверенный PostgreSQL 16 выполняет:

```text
SQL / изменения shared pages / генерация WAL
 -> commit record -> локальный flush WAL -> commit status в pg_xact
 -> SyncRepWaitForLSN, если ожидание настроено и требуется
 -> возврат из RecordTransactionCommit
 -> ProcArrayEndTransaction -> освобождение locks -> обычный COMMIT response
```

`RecordTransactionCommit` прямо указывает: во время синхронного ожидания транзакция остаётся работающей в ProcArray и удерживает блокировки. `CommitTransaction` удаляет её оттуда позже. Поэтому **отметка committed в pg_xact сама по себе не означает, что обычные новые MVCC snapshots уже видят эти строки, пока backend ждёт**. Исполнение SQL до согласования нельзя подставлять вместо доказательства порядка публикации. [Ожидание](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/transam/xact.c#L1458-L1515), [порядок ProcArray](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/access/transam/xact.c#L2261-L2291).

Это разбор обычной commit-ветки, не всех операций и версий PG. Prepared transactions, parallel/subtransactions, нетранзакционные операции и внешние эффекты требуют отдельных цепочек.

## Почему это ещё не правило apply из Raft

| Граница | Что даёт штатная синхронная репликация | Что требуется от интеграции консенсуса |
| --- | --- | --- |
| Обычная видимость primary | Обязательное sync wait предшествует удалению из ProcArray. | Связать ACK с выбранной историей и составом; обеспечить настройки и полномочия. |
| Отмена и настройки | Ожидание можно пропустить или отменить; уже локально committed транзакция не откатывается. | Определить поведение при отказе, неизвестный исход и допустимость публикации без нужного сертификата. |
| Страницы и restart | Страницы изменяются до ожидания; локально flushed commit WAL может сохраниться без требуемого remote ACK. | Recovery/rejoin должны выбрать окончательную историю и исправить расходящиеся данные. ProcArray находится в памяти и не является сертификатом восстановления. |
| Физическая standby | Получение, flush и replay — разные позиции. Standby может replay commit record до получения primary полного настроенного набора ACK. | Ограничить нужный replay/publication либо доказать безопасность правил обслуживания, выбора и fencing. |
| Ответ клиенту | Обычный успешный COMMIT ждёт настроенное sync-условие. | Отдельно определить допустимую потерю данных, failover eligibility, сессии и дедупликацию повторов. |

Ветви отмены прямо предупреждают: транзакция уже committed локально, но могла не дойти до standby. Они завершают ожидание, не отменяя транзакцию. Для настроек есть ранний выход. [Настройки](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/replication/syncrep.c#L149-L178), [отмена](https://github.com/postgres/postgres/blob/c372fbbd8e911f2412b80a8c39d7079366565d67/src/backend/replication/syncrep.c#L245-L283).

Полезная постановка задачи: **какая существующая граница PG обеспечивает каждую гарантию и где нужен дополнительный устойчивый сертификат или барьер**. Одного подсчёта «две головы против трёх» недостаточно. Исполнение primary конкурентно и спекулятивно; это не standby redo с единственным apply cursor. Raft `commitIndex` — знание конкретного сервера о принятом префиксе; на follower оно может отставать, это не синхронно одинаковая переменная всех узлов.

## Какие способы интеграции установлены в корпусе

| Реализация | Native функциональность | Установленный стык agreement/PG | Актуальная граница доказательства |
|---|---|---|---|
| [dirac](dirac-pg-raft/architecture-analysis.ru.md) | FUSE либо patched WAL/commit hooks; native standby redo | Прослежены fsync/sync_rep modes, sync flags, committed-WAL materialization и restart ledger install | Нужны fault tests physical page repair и durability PGDATA restore |
| [Neon](neon-safekeepers/architecture-analysis.ru.md) | Modified compute, native SyncRep/walsender feedback | Quorum commitLsn feedback; прослежены acceptor startup syncfs, term/history и staged bootstrap | Compute/pageserver publication и полный membership/retention lifecycle частичны |
| [PolarDB X-Paxos](polardb-x-paxos/architecture-analysis.ru.md) | Core XLogFlush, walreceiver, startup/promotion | Прослежены normal physical-flush→descriptor ACK и core wait/recovery | Term/vote metadata без fsync; special append/membership/baseline branches частичны |
| [ShardPG](shardpg/architecture-analysis.ru.md) | PartWAL/buffer/transaction hooks, custom redo, SPI projections | Прослежены durable data/descriptor ACK, native prepared verdicts и baseline producer/replay/admission | Full patched-PG crash/concurrency/transport/fork coverage неполон |
| [ProtectDB](protectdb/architecture-analysis.ru.md) | Modified BCDB/PG executor | Committed batches входят в executor; traced safe-ledger intent/claim/finalize call sites | Необходимые ledger source/header отсутствуют в pin; atomicity/build и complete snapshots не удостоверены |
| [Orochi](orochi-db/architecture-analysis.ru.md) | Optional extension worker, native prepared participants | Восстановлен intended decision path, включая fail-open wait/error | Worker-local pointer недоступен backend submit/peer RPC; connected end-to-end decision consensus не установлен |
| HA control planes | Native streaming/SyncRep settings, promote/stop/rewind/basebackup | Прослежены конкретные quorum transitions, eligibility/fence actions | Нужен совместный proof control authority/acknowledged data/SQL publication; direct-session/host-pause tests неполны |
| PG-backed Raft stores | Native SQL transactions/WAL | Различены реальные callback/effect/progress по каждой реализации | Adapter не заменяет full Raft runtime; broken adapters/missing snapshot/install отмечены явно |

Закреплённые пути и ограничения проверки находятся в досье. Это установленные механизмы интеграции, не доказательство корректности всей системы. Native commit/syncrep, точные PG16 adapter sources Neon и отдельная проверка API heap_modify_tuple закреплены в [реестре зависимостей](review-dependency-sources.json); загрузки отдельных файлов не являются полными checkout репозиториев.

**Выполненный эксперимент:** [PG17.6: primary/standby visibility, cancellation и local crash recovery](experiments/native-syncrep-boundaries.ru.md).
