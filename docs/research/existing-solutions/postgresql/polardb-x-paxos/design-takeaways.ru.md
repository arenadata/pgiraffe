# PolarDB X-Paxos: Архитектурные выводы для PGiraffe

[English](design-takeaways.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## 💡 Встроить consensus dependency в существующий core flush

На writable DMA data-node path fast и normal return XLogFlush оба проверяют consensus; обычный permanent buffer и synchronous COMMIT получают тот же gate. Это конкретный способ связать local durable и cluster accepted frontiers. Цена — core fork и ограничения availability при потере quorum. [Fast][xlog-fast], [normal][xlog-end], [buffer][buffer].

## 💡 Descriptor log требует доказательства named bytes

Consensus entries с LSN/TLI не дублируют весь payload. Выгода хранения имеет цену cross-stream ordering: follower сначала должен иметь durable правильные bytes, затем подтверждать descriptor. Численного LSN/TLI недостаточно для полного ancestry proof. [Adapter][adapter], [predicate][byte-check].

## 💡 Восстановление — часть role transition

Core recovery и postmaster связывают выбор роли с потоками WAL и завершением старых backends. Это сильнее одного role flag, но не готовый physical undo. [Recovery][recovery], [postmaster][pm].

## ⚠️ Название flush не доказывает fsync

Term/vote path заканчивается write/close без обязательной durable sync. Для PGiraffe каждый stable-before-reply contract нужно проверять до syscall и directory boundary, включая error policy. Это установленная source граница, не выполненный power-loss опыт. [Vote][vote], [writer][meta-write], [error policy][meta-api].

## ⚠️ Нельзя переносить native PG assumptions между forks

Default CTS/CSN, early COMMITTING, условный DDL flush и special DMA modes требуют собственных traces. «База PostgreSQL» не означает одинаковые CLOG/MVCC/SQL semantics. [Default][compile], [CSN][csn], [truncate][truncate].

## ❓ Открытые обязательства

Полный вариантный протокол выборов/membership, все physical install/rejoin, SQL read authority и эксплуатационный endpoint/upgrade contract остаются недостаточно доказанными. API normal/forced нельзя объединять. [Реестр](source-verification.ru.md).


## Условие ожидания и отмена

На writable DMA data node `flush=true` wait не имеет обычного пользовательского deadline: timedwait служит polling, cancel не равен rollback или освобождению ожидания. Это существенная цена availability и операционного сопровождения. Устойчивый descriptor ACK дополнительно требует `fsync=on`; отсутствие term/vote fsync этим не исправляется. [Wait][core-wait], [sync wrapper][fsync-switch], [полная цепочка](commit-barrier-analysis.ru.md).

Остановка сессий относится к обработанному PG downgrade. Engine check-quorum и relay в postmaster — отдельные этапы; при ещё неизвестном новом leader ID/address relay может не отправить downgrade немедленно. Поэтому данный механизм не доказывает свежесть произвольного SELECT на старом узле в этом интервале. [Relay][role-relay].

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[buffer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/buffer/bufmgr.c#L2714-L2755
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[vote]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1418
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327


**Дополнение:** page persistence и SQL publication требуют разных доказательств. Async CTS сохраняет LSN-зависимость, по которой его LRU page writer вызывает core flush; это не равнозначно ожиданию async COMMIT в SQL backend. Recovery также проверяется по источникам WAL, с явными checkpoint/initialization исключениями. [CTS writer][cts-page-write], [local recovery][recovery-local-init].

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329
