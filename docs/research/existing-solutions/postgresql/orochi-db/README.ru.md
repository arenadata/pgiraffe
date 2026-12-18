# howlerops/orochi-db

[English](README.md) | Русский

Углублённая проверка: обычный backend не может предложить решение worker-local Raft node; все три decision wrappers достигают одной NULL-проверки. Executor продолжает native participant commits. См. архитектурный разбор.

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`38f0228648b344829ce62b0a27286fe1067d66f2`](https://github.com/howlerops/orochi-db/tree/38f0228648b344829ce62b0a27286fe1067d66f2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/howlerops--orochi-db`. Исходники проекта не изменялись.

## Сборка и архитектура
PG extension содержит собственный C Raft, отдельные Raft WAL/state files рядом с native PG WAL. Объект — **PREPARE/COMMIT/ABORT решений distributed transactions**, не physical WAL bytes. По умолчанию Makefile подключает `raft_stubs.c`; full workers/integration требуют `RAFT_INTEGRATION`. Stub возвращает success submit/wait и always leader. [Build switch](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59-L66), [stubs](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_stubs.c#L55-L91). Гарантии optional code нельзя переносить на default build.

Full worker создаёт Raft node/apply callback. Apply обновляет transaction-status tracker/optional application callback. [Worker](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L201-L232), [apply](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L324-L377). Native PG participants исполняют SQL/prepare со своим WAL; Raft decision — второй протокол, которому нужна recoverable/atomic связь с prepared transactions.

## Поведение, существенное для safety
Commit проверяет `term(N)==currentTerm`, apply проходит committed prefix по порядку. Собственный WAL синхронизируется, но persistence errors только warning/void return. Hard state term/vote перезаписывается in-place и fsync, при ошибке тоже void. Поэтому Figure 2 durability нельзя выводить из продолжения RPC. [Commit/apply](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L669-L722), [log](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_log.c#L481-L513), [hard state](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1818-L1857).

Ключевой факт интеграции: `orochi_commit_distributed_transaction` **продолжает commit participants после proposal failure/timeout Raft replication**; nonleader тоже может commit локально. [Decision gate](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/executor/distributed_executor.c#L1622-L1648). Даже optional full path не обеспечивает durable quorum decision before participant commit. Условный сценарий: participant commit после timeout без recoverable quorum decision; restart coordinator обязан разрешить outcome по другим durable evidence, которых здесь не установлено. Это вывод по коду, не fault test.

## Границы и PGiraffe
Engine имеет snapshot/compaction/read-index API; полная установка transaction state, prepared-transaction recovery, joint membership, связь SQL snapshot/read не установлены. Counters/metadata read index не дают произвольную SQL linearizability. Native WAL/MVCC/replay идут самостоятельно, PG-wire migration/dedup contract не установлен.

PGXS build/авторские тесты не запускались (`pg_config` недоступен), сервисы не стартовали. Q1–Q4/Q8–Q10/Q13–Q17/Q19: релевантна **decision-log архитектура**, но default stubs/fail-open commit — существенные ограничения. Углублённая проверка также установила: libpq peer RPC достигает обычного backend и worker-local NULL guard; tracker process-local. Далее: реализовать реальный backend/worker/RPC bridge, затем проверять fail-closed persistence/decision и in-doubt 2PC recovery. Это не WAL Raft.

## Доступность и лицензия

- `howlerops/orochi-db`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
