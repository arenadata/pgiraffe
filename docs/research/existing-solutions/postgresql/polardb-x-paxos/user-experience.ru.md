# PolarDB X-Paxos: Пользовательский опыт

[English](user-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Подключение и SQL

SQL исполняет PostgreSQL data node. DMA задаёт storage/role coordination, но не единый доступный клиентский адрес, credential distribution или session migration. Эти свойства нужно искать в конкретной внешней поставке; этому pinned core их не приписываем. PG11.2-based fork с CSN и возможными distributed modes не сертифицирован как поведенчески идентичный vanilla PG18. [Version][version], [default compile][compile], [transaction path][commit].

## COMMIT и потерянный ответ

При ordinary synchronous path modified XLogFlush ждёт quorum раньше terminal status. `synchronous_commit=local` не означает отключение этого core gate; `off` может выбрать async path. Неуспешный wait приводит к `_exit`, поэтому клиенту нельзя обещать конкретный SQLSTATE или безопасный автоматический retry. Потеря ответа не означает отсутствия committed WAL. [Core][xlog-fast], [commit branches][commit], [failure][wait-fail].

## Failover и чтение

Обработанный downgrade завершает children; сохранения temp tables, prepared statements, locks и открытой transaction на новой сессии из этого механизма не следует. Нет установленного общего SQL request-ID/result dedup API в рассмотренном DMA wait/command path. [Postmaster][pm], [command interface][command].

Streaming replay gate ограничивает physical recovery path; local/archive initialization рассматривается отдельно. Этот gate защищает выбранную recovery history, а не само по себе свежесть SQL snapshot на старом/новом узле. Полный SQL ReadIndex/lease authority contract для существующих сессий здесь не доказан. Driver matrix, poolers и runtime failover не запускались.

## Для PGiraffe

Ранний core wait делает условия COMMIT понятнее, чем один поздний proxy ACK. Цена — fork, полная настройка PG replication/DMA, отсутствие доказанной единой endpoint/session модели и установленная metadata durability граница. Не обещать пользовательскую гарантию, опираясь лишь на название consensus engine.


## Условие ожидания и отмена

На writable DMA data node `flush=true` wait не имеет обычного пользовательского deadline: timedwait служит polling, cancel не равен rollback или освобождению ожидания. Это существенная цена availability и операционного сопровождения. Устойчивый descriptor ACK дополнительно требует `fsync=on`; отсутствие term/vote fsync этим не исправляется. [Wait][core-wait], [sync wrapper][fsync-switch], [полная цепочка](commit-barrier-analysis.ru.md).

Остановка сессий относится к обработанному PG downgrade. Engine check-quorum и relay в postmaster — отдельные этапы; при ещё неизвестном новом leader ID/address relay может не отправить downgrade немедленно. Поэтому данный механизм не доказывает свежесть произвольного SELECT на старом узле в этом интервале. [Relay][role-relay].

[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327
