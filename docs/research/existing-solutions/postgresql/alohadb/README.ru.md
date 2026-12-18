# Vern-AllWorks-LLC/alohadb

**Глубокая перепроверка, 2026-12-18:** Core prototype остаётся неактивным: в проверенном executable path отсутствуют initialization, response transport и backend wait consumers. Глубокий анализ фиксирует durable-state, term-map и publication gaps, не представляя его работающей SQL replication.

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`8d19750889d8269bbeefa65627479d676b5ff115`](https://github.com/Vern-AllWorks-LLC/alohadb/tree/8d19750889d8269bbeefa65627479d676b5ff115). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/Vern-AllWorks-LLC--alohadb`. Исходники проекта не изменялись.

## WAL-as-Raft прототип PG core, не рабочий commit path
Fork содержит ~1700 строк core-прототипа: Raft index = WAL LSN, physical bytes идут штатным streaming, отдельные CopyData несут term/position/leaderCommit. Второй SQL payload log не задуман. **Pinned README прямо говорит, что настройки `replication_mode=raft` пока не действуют**. Код подтверждает существенные разрывы проводки. [Ограничение автора](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1882-L1888), [metadata envelope](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L224-L240).

Build включает raft/config/log/RPC, shared memory зарегистрирована, sender/receiver вызывают `RaftTick` в Raft mode. Но symbol search не нашёл **вызова `RaftInit`**, wait на `commitCV`, вызовов `RaftLogRecordTermStart`/`RaftLogIsCommitted` вне definitions/declarations. `RaftTick` выходит при `initialized=false`. Raft wait в `xact.c`/gate recovery publication на этом пути не найден. [Init](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L99-L122), [tick](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L391-L410), [только notification](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328). Комментарий о пробуждении backend не заменяет waiter.

## Представление и устойчивость
`currentTerm/votedFor` обнуляются в shared memory, durable store здесь нет. Комментарий называет их persistent, но новый postmaster их не сохраняет. Term map — **process-private static array на 64 диапазона**, при отсутствии mapping возвращает currentTerm. Это не stable history/interprocess agreement. [Reset](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L73-L90), [map](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L29-L92), [record helper](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L97-L123).

Commit выбирает majority flushed LSN и пытается проверить current term. Неполная term map не доказывает §5.4.2. Более того, fallback повторно захватывает `RaftCtl->mutex`, уже удерживаемый caller: при отсутствующем mapping этот путь самозаблокируется, если его инициализировать/вызвать. [Caller](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328), [fallback](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L78-L89). Вывод по коду, runtime не воспроизводился.

## Репликация, отказы, lifecycle
AppendEntries считает WAL уже записанным **или будущим**, проверяет prev LSN/term и двигает отдельный commit cursor, не исправляет страницы и не ограничивает replay quorum commit. [Follower](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L346-L389). Helper follower-to-sender явно оставляет send path stub. [Transport](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L191-L220). Raft leader transition шлёт heartbeat, но не делает PG promote/durable term boundary. [Role](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L192-L216).

Native SQL/MVCC/local commit/timeline/recovery/streaming остаются data path. Не установлены conflicting-tail repair, restart election safety, physical snapshot install, joint membership, client dedup, SQL ReadIndex. Static config не заменяет safe transition §6.

## PGiraffe и проверка
Прямо релевантна **WAL + metadata** модель без duplicate WAL payload: Q1–Q4/Q8–Q10/Q13–Q17/Q19. Полезный перечень недостающих связей: persistent terms, shared LSN-to-term history, init, waiters, replay/publication gate, promotion, repair. Это не доказательство достаточности добавления Raft полей в walsender.

Прочитаны log helpers/core paths, выбранные RPC/transport/build call sites. PG fork build/services/авторские тесты не запускались. Далее: wiring до runtime protocol tests, framing, per-peer routing, crash/power-loss. Исследуется unfinished prototype, не выносится verdict всему AlohaDB.

## Доступность и лицензия

- `Vern-AllWorks-LLC/alohadb`: публичные исходники; основание лицензии: [COPYRIGHT (PostgreSQL-style)](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/COPYRIGHT), [LICENSE (MIT)](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/LICENSE).
