# PolarDB X-Paxos: Развёртывание и администрирование

[English](admin-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Развёртывание

Собирается весь PolarDB fork и включённый X-Paxos, не отдельно устанавливаемый PGXS extension. База configure — PG11.2, engine VERSION — 1.9.9.8. Нужно зафиксировать compile flags, node role (data/logger), DMA addresses, physical replication user/transport и PGDATA. Sample содержит `polar_enable_dma`, thread/port/election/pipeline/packet параметры; sample defaults не являются проверенной конфигурацией. [PG][version], [engine][engine], [settings][config].

## Bootstrap и обслуживание

Подготовка физической копии, её recovery boundary, сохранённый descriptor/meta state и последующая learner eligibility должны быть согласованы. Наличие ADD_LEARNER и learner→follower не доказывает выполненную передачу PGDATA. Logger не является запасным data node с полной копией relations. [Commands][members], [recovery][recovery].

Для диагностики source определяет раздельные consensus term/index, synced LSN/TLI, physical flushed/appended LSN, purge и queue counters. Это полезные observability coordinates, не сертификат доступности quorum на момент SQL-чтения. [Status fields][status].

## Смена ролей, purge и ошибки

Обработанный downgrade data node останавливает children через postmaster. Physical wait error может оборвать backend; metadata write error abort-ит процесс. Самостоятельная очистка consensus_meta не является процедурой repair. [Postmaster][pm], [wait][wait-fail], [metadata][meta-api].

Normal purge имеет keep-size/страничные условия; forced purge/single mode/match-index overrides — другие контракты. Полный runbook, связывающий backup/WAL retention, learner install, term/vote и return old primary, не установлен. [Purge][purge], [override dispatch][members].

## Обновления и применимость

Полная совместимость форматов с новым stock PG, rolling upgrade смешанных X-Paxos/PG версий, все tablespaces, logger variants и независимые restart исходы не проверены. Metadata fsync gap подтверждён именно для ordinary filesystem path; detected-error abort не устраняет его. Strict service contract требует закрыть этот вопрос до эксплуатационных обещаний. Performance/RTO не измерялись.


## Условие ожидания и отмена

На writable DMA data node `flush=true` wait не имеет обычного пользовательского deadline: timedwait служит polling, cancel не равен rollback или освобождению ожидания. Это существенная цена availability и операционного сопровождения. Устойчивый descriptor ACK дополнительно требует `fsync=on`; отсутствие term/vote fsync этим не исправляется. [Wait][core-wait], [sync wrapper][fsync-switch], [полная цепочка](commit-barrier-analysis.ru.md).

Остановка сессий относится к обработанному PG downgrade. Engine check-quorum и relay в postmaster — отдельные этапы; при ещё неизвестном новом leader ID/address relay может не отправить downgrade немедленно. Поэтому данный механизм не доказывает свежесть произвольного SELECT на старом узле в этом интервале. [Relay][role-relay].

[config]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/polar_dma.conf.sample#L35-L52
[engine]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/VERSION#L1-L1
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[status]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/polar_dma.h#L45-L105
[version]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/configure.in#L18-L34
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327
