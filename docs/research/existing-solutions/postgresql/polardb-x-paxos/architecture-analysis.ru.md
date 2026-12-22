# polardb/PolarDB-for-PostgreSQL: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `92b47e57851bb29b58d3b5afb6c44751588122be`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и два хранилища

Публичная ветка DMA/X-Paxos, не закрытый Parallel Raft. PG WAL хранит bytes; consensus log — term/index/operation, LSN/TLI и optional values. Metadata содержит term/vote/configuration/commit/purge. SQL исполняет PG; consensus process добавляет descriptor flushed WAL под WAL-term lock после проверки leadership. Последовательный index не взаимозаменяем с record-end LSN.

Исходники: [src/include/polar_dma/consensus_log.h:31–86](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86), [src/backend/polar_dma/consensus_repl.c:1338–1415](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1415).

## ACK физических bytes и барьер PG

Walreceiver follower fsync-ит WAL, затем публикует ConsensusSetXLogFlushedLSN. Batch adapter вызывает ConsensusLOGAppend(flush=false,check_lsn=true), ждёт physical term/LSN/TLI, затем ConsensusLOGFlush. Partial append возвращает фактический index и appenderror; failed flush вызывает abort. Leader appendWithCheck фактически передаёт check_lsn=false и зависит от producer flushed-point. Core XLogFlush вызывает polar_dma_xlog_commit в critical section; failed wait завершает процесс, не выдаёт SQL ACK. В обычной synchronous xact ветке барьер предшествует terminal CTS/CSN по умолчанию (debug CLOG условен), а не только reply. Ранний COMMITTING/CSN assignment не означает terminal commit. Mock-start, cache, duplicate и log-only ветки ещё требуют полного proof ancestry/durability.

Исходники: [src/backend/replication/walreceiver.c:1468–1492](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1492), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:190–273](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L273), [src/backend/polar_dma/consensus_log.c:662–680](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L662-L680), [src/backend/polar_dma/consensus_repl.c:1517–1593](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1593), [src/backend/access/transam/xlog.c:13789–13828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13828), [src/backend/access/transam/xact.c:1301–1316](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1301-L1316).

## Новая находка: metadata flush не является durable sync

Paxos onRequestVote задаёт votedFor_, вызывает setMetaData(keyVoteFor), затем возвращает granted; adapter направляет term/vote в ConsensusMetaSetInt64(...,true). consensus_meta_flush_internal считает CRC, открывает consensus_meta O_RDWR|O_CREAT, пишет и закрывает. В пути нет fsync/fdatasync/O_SYNC, temp replacement или directory sync. Caller игнорирует результат setMetaData, однако ConsensusMetaSetInt64 вызывает abort при обнаруженной ошибке write/close. Fail-stop не заменяет отсутствующий fsync. Поэтому durable-before-vote отсутствует в проверенном пути на обычной FS, несмотря на имя flush. Это source finding, не power-loss experiment и не оценка закрытых продуктов/специальных storage guarantees.

Исходники: [src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc:1390–1417](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1417), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:330–366](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L330-L366), [src/backend/polar_dma/consensus_log.c:1763–1828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828), [src/backend/polar_dma/consensus_log.c:1903–1991](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1991).

## Crash, recovery и пределы обслуживания

Выведенный сценарий: дать vote после close, потерять питание до persistence page cache, восстановить предыдущую valid metadata, дать другому candidate голос в том же term. Torn in-place update может вместо этого дать CRC failure и остановить startup: fail-stop availability отличается от восстановления старого valid state. Runtime reproduction ещё нет. Streaming recovery ждёт consensus positions; local/archive caller отдельно допускает checkpoint fetch и initialization при невалидном synced LSN. State machine учитывает received/committed TLI, выключает receiver и обрезает divergent WAL; promotion ждёт consensus и согласует minRecoveryPoint. Hooks реальны, но не доказывают undo произвольного divergent heap. Полные configuration/learner admission, purge/backup boundary, restart reconciliation metadata, SQL freshness и client dedup остаются неполными. X-Paxos оценивается по собственному контракту, не автоматически по Raft joint-consensus.

Исходники: [src/backend/access/transam/xlog.c:13335–13471](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| consensus_meta; adapter | write+close без durable sync | Term/vote/config; regression не допустим | Read+CRC; риск old valid state |
| Consensus log; adapter | Normal batch flush | Descriptor index/term/LSN/TLI | Отдельно от physical WAL |
| PG WAL; walreceiver | fsync до published flush | Append затем checked descriptors | Startup gates/truncation; ancestry частично |
| PGDATA; PG | Native pages, изменённый flush | Execution до WAL quorum | Promotion/recovery gates, repair proof частичен |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Stable term/vote → metadata flush |durable sync отсутствует в пути |
| Descriptor ACK → local WAL flush |batch path установлен; alternate modes частично |
| SQL commit → core XLogFlush |ordinary sync path установлен; остальные частично |
| Restart/promotion → consensus gates |gates установлены; ancestry/repair частично |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Native WAL и отдельные descriptors |
| Q2 | Consensus index и LSN/TLI |
| Q3 | Отдельный consensus term |
| Q4 | Metadata flush без durable sync |
| Q5 | Flushed positions, не one-record entries |
| Q6 | Обычный leader добавляет kNop; commit guard требует текущий term. CDR/special modes отдельно. |
| Q7 | Core DMA вместо Raft rmgr |
| Q8 | Term/index consensus log |
| Q9 | Purge/meta и PG recovery; snapshot proof неполон |
| Q10 | Numeric check есть; ancestry частично |
| Q11 | Core hooks; proof страниц частичен |
| Q12 | Bound не измерен |
| Q13 | Стоимость repair не измерена |
| Q14 | Core flush защищает terminal CTS/CSN в synchronous ветке и обычный permanent FlushBuffer; conditional truncate/2PC прослежены, async CTS page writer также вызывает XLogFlush по сохранённой LSN-зависимости; all-PGDATA persistence не доказан. |
| Q15 | Bootstrap learner/data не завершён |
| Q16 | Core flush barrier установлен |
| Q17 | Полный SQL ReadIndex proof отсутствует |
| Q18 | Terminal CTS/CSN и ProcArray ordering прослежены; полная read/publication composition частична |
| Q19 | Lock/conflict proof неполон |
| Q20 | Current-term no-op закрепляет prefix в отдельном consensus log; это не native-WAL-only certification. Metadata sync gap сохраняется. |

## Проверки и незавершённое

Native PostgreSQL/libconsensus build, cluster и power-loss tests не запускались. Содержательная runtime-проверка требует этого patched PG fork и native X-Paxos/DMA dependencies; Cargo не относится к сборке. Отсутствие metadata fsync установлено по adapter/caller source; power-loss сценарий не выполнен. Alternate append modes и полный physical bootstrap/rejoin разобраны частично.

[Краткое досье и ранее проверенные источники](README.ru.md).

<a id="static-2026-12-22"></a>

## Статическое углубление 2026-12-22

Дополнительно прослежены fast path XLogFlush, postmaster downgrade, native 2PC и conditional relation truncate. Уточнено, что default fork публикует terminal CTS/CSN, а CLOG debug path условен; COMMITTING назначается раньше COMMIT WAL. Metadata durability gap повторно проверен до write/close. [Подробности](commit-barrier-analysis.ru.md), [core][xlog-fast], [definitions][compile], [CTS][csn], [writer][meta-write].

[Six-question brief](analysis-brief.ru.md) · [Components](project-overview.ru.md) · [Diagrams](architecture-overview.ru.md) · [Commit/recovery chains](commit-barrier-analysis.ru.md) · [Source register](source-verification.ru.md) · [UX](user-experience.ru.md) · [Administration](admin-experience.ru.md) · [PGiraffe takeaways](design-takeaways.ru.md).


## Результат независимой перепроверки

Прослежены ordinary leader `kNop` → current-term commit guard, сериализованный membership change и фактический descriptor SLRU sync. Уточнены `fsync=on`, область writable XLogFlush и отсутствие обычной отмены flush=true wait. Term/vote writer по-прежнему не вызывает durable sync. [Подробности](commit-barrier-analysis.ru.md), [no-op][engine-leader], [guard][engine-commit], [sync][slru-sync], [wait][core-wait].

[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[engine-leader]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1065-L1116

[engine-commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2717-L2778

[slru-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L830-L901

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772


**LSN-зависимость async CTS прослежена до записи страницы.** `CTSLogSetCSN` сохраняет commit LSN в `group_lsn`; `CTSLOGShmemInit` передаёт массив групп в partitioned LRU. Его `LruPhysicalWritePage` находит максимальный валидный LSN страницы и вызывает `XLogFlush` до файловой записи. На writable DMA data node этот вызов снова включает consensus wait. Это установленная зависимость persistence конкретной CTS-страницы, а не задержка SQL-видимости/ответа async COMMIT и не общий proof всех SLRU или concurrent updates. [Setter][cts-lsn-update], [wiring][cts-lru-init], [page writer][cts-page-write].

**Преобразование index → WAL LSN:** consensus loop читает entry для нового committed index, записывает `CommitIndexMetaKey`, затем публикует LSN/TLI через `ConsensusSetSyncedLSN`; только после этого будит PG waiters. Это отдельная стадия между engine commit index и завершением `XLogFlush`. Запись commit metadata использует тот же writer без обязательного sync; mapping не устраняет metadata durability gap. [Mapping][commit-lsn-map], [waiters][core-wait].

Recovery gate зависит от источника WAL: streaming ждёт commit; local/archive отдельно допускает checkpoint fetch и путь с ещё невалидным synced LSN. Это не универсальный запрет любого redo до consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init].

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329

[commit-lsn-map]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1484-L1508

[cts-lsn-update]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L425-L475

[cts-lru-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L741-L755

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186
