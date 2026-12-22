# PolarDB X-Paxos: статическая перепроверка

[English](source-verification.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

Шесть Analysis Questions и PGiraffe Q1–Q20 — разные списки. Q1–Q20 сохранены в architecture-analysis; они не являются обязательствами чужого продукта.

**Статусы:** К — установлено по коду; У — условно при предпосылках; Н — отсутствует в проверенном пути; О — недостаточно оснований. Статус относится к утверждению, не ко всему проекту.

| Вопрос / цепочка | Установленный ответ | Статус | Условия | Доказательства | Недостающее звено / граница |
| --- | --- | --- | --- | --- | --- |
| S01. Representation | WAL bytes и term/index/LSN descriptors раздельны; variable operations отличаются. | К | Публичный DMA/X-Paxos; обычные fixed entries | [Code][layout] | Special variable operations рассматриваются отдельно |
| S02. Physical ACK | Normal batch проверяет physical flush до descriptor flush; special modes не сертифицированы. | К/У | Normal data-node batch; check_lsn=true | [Code][adapter] | Duplicate/cache/mock/log-only и ancestry composition |
| S03. Core wait | Fast/normal return XLogFlush подключают consensus на DMA data nodes. | К/У | DMA включён; writable data-node fast/normal XLogFlush | [Code][xlog-fast] | Все async/alternate callers и bypass modes |
| S04. Failed wait | False wait result завершает процесс; это не successful SQL ACK или доказанный rollback. | К | False result дошёл до critical-section failure | [Code][wait-fail] | Exit не доказывает physical rollback или repair |
| S05. Term/vote persistence | Есть write/close; обязательной durable sync в проверенном ordinary-FS path нет. | К/Н | Рассмотренный Linux ordinary-filesystem path | [Code][meta-write] | Нет durable sync: power-loss-safe metadata не установлена |
| S06. Transaction status | Default CTS/CSN отличается от debug CLOG; COMMITTING раньше COMMIT WAL, terminal status после flush только в synchronous ветке; async передаёт LSN-зависимость. | К/У | Default ENABLE_DISTRIBUTED_TRANSACTION; debug CLOG выключен; synchronous/async различаются | [Code][csn], [branches][commit] | Все snapshot/CTS/CSN concurrency и alternate builds |
| S07. 2PC | PREPARE и finish имеют mandatory XLogFlush; полный GXACT recovery шире. | К/У | Native PREPARE/finish mandatory flush paths | [Code][prepare] | Полная GXACT restart и role-change composition |
| S08. DDL / pages | FlushBuffer покрыт; truncate имеет условный flush; общего запрета записей PGDATA нет. | К/О | Permanent-buffer path; truncate flush условен | [Code][truncate] | Остальные SLRU/checkpoint/bulk/tablespace paths; CTS page dependency рассмотрена отдельно в S18 |
| S09. Role loss | Обработанный downgrade завершает PG children; host pause не callback. | К/У | Postmaster обработал уведомление downgrade | [Code][pm], [relay][pg-role-relay] | Отсутствующий новый leader ID/address может задержать PG downgrade; arbitrary SQL-read fencing не доказан |
| S10. Recovery / repair | Есть consensus recovery gates/truncate; полные ancestry/page undo/install не доказаны. | К/О | Вызываются recovery wait и divergence paths | [Code][recovery] | Полная ancestry, пригодность physical copy и interrupted install |
| S11. Membership / bootstrap | Есть engine commands; полный PGDATA admission proof и Raft-joint equivalence не установлены. | К/О | Допущенная engine configuration; normal admin commands | [Code][members] | PGDATA readiness и interrupted membership protocol |
| S12. Purge / overrides | Normal/forced contracts различны; retained physical state проверяется отдельно. | К/О | Normal purge отдельно от явных force overrides | [Code][purge] | WAL retention/copy admission proof при forced deletion |
| S13. Client/read/upgrade | Полные SQL authority, lost-reply resolution, endpoint continuity и mixed-version runbook не доказаны. | О | Только рассмотренные public interfaces и source paths | [Code][command] | Политика endpoint поставки, SQL authority и version runbook |
| S14. Current-term certification | Ordinary leader создаёт kNop; commit guard проверяет current term. | К/У | Default synchronous engine; вне commit-dependency recovery | [No-op][engine-leader], [guard][engine-commit] | Metadata durability и special modes остаются отдельными |
| S15. Membership serialization | Один pending kConfigureChange; timeout не откатывает change. | К/У | Обычный engine configuration path | [Wait/protocol][config-wait] | Полный variant-specific interrupted-transition proof и PGDATA admission |
| S16. Sync / cancellation | Descriptor SLRU вызывает GUC-зависимый pg_fsync; flush=true wait не имеет обычной cancel/deadline ветви. | К/У | Writable DMA data node; fsync=on для strict storage claim | [SLRU][slru-sync], [GUC][fsync-switch], [wait][core-wait] | Directory durability нового segment и эксплуатационная политика ожидания |
| S17. Recovery source scope | Streaming gate отличается от local/archive и checkpoint/initialization ветвей. | К/У | DMA data node; выбранный источник WAL | [Caller][recovery-local-entry], [initialization][recovery-local-init] | Полная startup ordering с восстановлением metadata, promotion и SQL readiness |
| S18. Async CTS persistence | group_lsn доходит до XLogFlush перед CTS page write. | К/У | Валидная LSN-зависимость; partitioned LRU; writable DMA path | [Setter][cts-lsn-update], [wiring][cts-lru-init], [writer][cts-page-write] | Concurrency всех CTS updates; visibility/read authority не выводится из page persistence |

## Предпосылки и цепочки доказательства

Проверяются именно закреплённые версии и указанные режимы. Требуются корректная identity/configuration, исключённые режимы без sync для strict claim и storage, соблюдающий write/sync/rename contract. Условия ACK, публикации, ошибки и restart привязаны к отдельным путям, не к имени метода. Полные цепочки и настройки: [commit-barrier-analysis](commit-barrier-analysis.ru.md). Компоненты: [project-overview](project-overview.ru.md); процессы/потоки: [architecture-overview](architecture-overview.ru.md).

## Что усиливает текущий разбор

Дополнительно прослежены fast path XLogFlush, postmaster downgrade, native 2PC и conditional relation truncate. Уточнено, что default fork публикует terminal CTS/CSN, а CLOG debug path условен; COMMITTING назначается раньше COMMIT WAL. Metadata durability gap повторно проверен до write/close. [Подробности](commit-barrier-analysis.ru.md), [core][xlog-fast], [definitions][compile], [CTS][csn], [writer][meta-write].

## Границы и сохранённые результаты

Открытые пункты в таблице не закрыты наличием схемы или количеством строк Q1–Q20. Нужны указанные конкретные cross-store, concurrency, identity, publication или lifecycle доказательства. Численные latency/throughput/RTO не выводятся из исходников. Старые tests/logs не изменялись и не перезапускались; Figure 8 не отмечена выполненной. Отсутствие runtime observation не превращает работающий механизм в отсутствующий.

## Источники и протокол

Pinned source: [polardb/PolarDB-for-PostgreSQL](https://github.com/polardb/PolarDB-for-PostgreSQL/tree/92b47e57851bb29b58d3b5afb6c44751588122be). Raft.pdf используется для сравнения обязанностей (§5–§8), не для переименования другого протокола в Raft. Source inventory закреплён в общем [manifest](../source-manifest.json).


## Независимый аудит: что изменилось

Подтверждён metadata sync gap по полной цепочке. Дополнительно установлены ordinary kNop/current-term commit, serialized membership, реальный SLRU sync и поведение cancel/deadline. Досье пригодно для изучения core integration, но не для утверждения полного durable consensus contract: term/vote sync и оставшиеся storage/variant assumptions этого не позволяют.

[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[prepare]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L1186-L1254
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[engine-leader]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1065-L1116

[engine-commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2717-L2778

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[slru-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L830-L901

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329

[commit-lsn-map]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1484-L1508

[cts-lsn-update]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L425-L475

[cts-lru-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L741-L755

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186
