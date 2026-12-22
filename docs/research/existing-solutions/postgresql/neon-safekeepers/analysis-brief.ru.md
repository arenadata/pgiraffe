# Neon Safekeepers: бриф по шести вопросам

[English](analysis-brief.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**Neon отделяет PostgreSQL compute от согласуемого WAL и от хранения страниц.** Walproposer передаёт physical WAL safekeepers; их Paxos-derived протокол выбирает историю и даёт quorum LSN. Pageserver получает разрешённый поток и хранит версии страниц; в настроенной synchronous ветви native SyncRep связывает ответ SQL COMMIT с quorum feedback. Это не реализация Figure 2 Raft один к одному.

## 1. Как согласованы log и WAL?

Raw WAL и control metadata safekeepers согласуются в LSN/term coordinates; quorum feedback удерживает PG SyncRep, а pageserver имеет отдельные ingest/disk/projected-remote/validated-visible границы. [Quorum][quorum], [feedback][feedback], [layers][ps-flush].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 2. Клиент при failover

Proxy/compute lifecycle выбирают backend; byte/session protocol не содержит общего SQL dedup. Замена compute создаёт новый PGDATA, не переносит существующий backend. [Proxy][proxy], [prepare][compute].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 3. Начальное состояние

Safekeeper pull переносит WAL/control snapshot с durable install; compute отдельно получает pageserver basebackup. Walproposer сверяет её стартовую границу с выбранной history и в обычном пути отказывает при несовпадении. [Guard][basebackup-guard]. [Pull][pull], [compute][compute].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 4. Смена состава

Есть generation-based membership и joint quorum; локальная установка более высокой generation не равна доказанному полному admin lifecycle. [Switch][membership], [joint quorum][quorum].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 5. Кто реплицирует

Walproposer→safekeepers несёт данные собственным протоколом; downstream использует PG replication framing. Native SyncRep переиспользован для ожидания, не как обычный remote PG standby. [Sender][send], [feedback][feedback].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 6. Объект журнала

Physical WAL bytes/record boundaries, term history и конфигурация; SQL commands не повторяются на safekeepers. Pageserver apply создаёт versioned data/metadata, не исполняет исходный SQL. [Append][append], [page batch][ps-batch].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435
