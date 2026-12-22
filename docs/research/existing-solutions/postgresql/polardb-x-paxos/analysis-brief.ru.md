# PolarDB X-Paxos: бриф по шести вопросам

[English](analysis-brief.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**Публичный PolarDB X-Paxos/DMA связывает физический WAL PostgreSQL с отдельным consensus-position log и ожиданием внутри ядра.** В отличие от payload-ledger Dirac, обычная consensus entry указывает WAL LSN/TLI: ACK обязан удостоверять соответствующие physical bytes. Исследуется конкретный PG11.2-based fork с X-Paxos v1.9.9.8, не закрытый Parallel-RAFT.

## 1. Как согласованы log и WAL?

Core XLogFlush ждёт consensus для flushed LSN; отдельный descriptor log связывается с actual WAL. Recovery gate зависит от источника WAL: streaming ждёт commit; local/archive отдельно допускает checkpoint fetch и путь с ещё невалидным synced LSN. Это не универсальный запрет любого redo до consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init]. [Core][wait-fail], [bytes][byte-check], [recovery][recovery-wait].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 2. Клиент при failover

В данном core path downgrade приводит к завершению PG children и restart. Это разрыв сессий; endpoint discovery/proxy continuity не реализуются одним DMA. [Postmaster][pm].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 3. Начальное состояние

Нужны физическая копия и совместимые WAL/consensus metadata. Engine learner/catch-up API не является полной копией PGDATA; complete admission/install proof остаётся открытым. [Commands][members], [backup/recovery gates][recovery].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 4. Смена состава

Состав меняется через сериализованную `kConfigureChange`; pending request сохраняется при timeout. Автоматическое добавление проходит learner → catch-up → member. Это не доказанная эквивалентность Raft joint consensus и не сертификат PGDATA. [Protocol][config-wait], [stages][config-add]. [Commands][command], [engine dispatch][members].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 5. Кто реплицирует

Physical WAL передаёт modified PG streaming; X-Paxos переносит отдельные descriptors. Native SyncRep не является основным consensus wait: он уже встроен в XLogFlush. [WAL receiver][wal-flush], [adapter][adapter], [gate][xlog-end].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).

## 6. Объект журнала

Обычные entries — term/index/op и WAL LSN/TLI; variable operations имеют отдельный payload. Это не SQL replication и не обязательное копирование всех WAL bytes в consensus log. [Layout][layout], [producer][producer].

Подробности: [архитектура](architecture-analysis.ru.md), [барьеры](commit-barrier-analysis.ru.md), [условия и пробелы](source-verification.ru.md).


[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[recovery-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13491-L13545
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[config-add]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L885

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329
