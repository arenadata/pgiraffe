# antioff/pgraft

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`5f0f24a59399d815e137793f6a1b27564d1d22d2`](https://github.com/antioff/pgraft/tree/5f0f24a59399d815e137793f6a1b27564d1d22d2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/antioff--pgraft`. Исходники проекта не изменялись.

## Исторический fork pgraft с другим apply
Packaging repository содержит раннюю C/Go extension в `pgraft/`, включая vendored etcd Raft. Сравнение pinned upstream выявило отличия Go runtime, apply C, main C, module manifest. Вывод нового upstream «SQL disabled/KV-only» на этот fork не переносится.

PersistentStorage оборачивает MemoryStorage. Ready пишет entries, hard state до messages, но прочитанные вызовы отбрасывают storage errors. [Ready](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1781-L1828). Normal `applyEntry` двигает Go applied cursor и лишь логирует готовность данных worker, SQL не исполняет. Отдельно C `pgraft_apply_entry_to_postgres` парсит запись и вызывает `SPI_execute`. **Наличие обоих не доказывает durable worker handoff.** [Go](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L1954-L1975), [C SQL](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_apply.c#L75-L116).

Manual snapshot содержит literal `pgraft_snapshot_data`, не сериализованную SQL DB/FSM. [Snapshot](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go.go#L2641-L2668). Задуманная топология: command/control log + local PG WAL каждого узла, не physical streaming consensus. SQL determinism/order, atomic applied cursor/SQL COMMIT, crash/snapshot recovery не установлены. Etcd rules не восполняют свойства adapter.

Fork-delta source review без PGXS/Go build/tests (`pg_config` недоступен). Q1–Q4/Q8–Q10/Q13–Q17: отдельный исторический command-before-SQL specimen, **не alias текущего upstream**. Требуется полный worker call-chain audit; SQL bypass, retry/dedup, reads, membership, PGDATA bootstrap открыты. Гарантии README не принимаются без проверки.

## Перепроверка: SQL apply не подключён к committed entries

Настоящее имя SQL-функции — `pgraft_apply_entry_to_postgres`, не `pgraft_apply_log_entry`. Поиск вызовов находит только `pgraft_go_apply_callback`; его файл `pgraft_go_apply.c` отсутствует в `OBJS`. Собираемый callback постановки в очередь существует, но Go его не вызывает; у `pgraft_dequeue_apply_entry` нет вызывающего кода в worker. Worker разбирает другую очередь команд. В проверенной сборке SQL helpers **не образуют связанного пути доставки committed entries**. Это уточняет прежнее «handoff не проверен»: работающая SQL-репликация здесь не показана. [Сборка](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/Makefile#L1-L6), [несобираемый bridge](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_apply.c#L12-L32), [enqueue](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_go_callbacks.c#L13-L28), [worker](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft.c#L316-L345), [очередь](https://github.com/antioff/pgraft/blob/5f0f24a59399d815e137793f6a1b27564d1d22d2/pgraft/src/pgraft_util.c#L426-L460).

Область поиска: отслеживаемые C/Go/header sources в `pgraft`, все ссылки на apply/dequeue и `dlsym` bindings. Runtime не запускался. Сначала нужно связать этот путь, затем проверять детерминизм SQL, атомарность эффекта/progress и exactly-once.

## Доступность и лицензия

- `antioff/pgraft`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
