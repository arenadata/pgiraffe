# polardb/PolarDB-for-PostgreSQL: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `92b47e57851bb29b58d3b5afb6c44751588122be`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и два хранилища

Публичная ветка DMA/X-Paxos, не закрытый Parallel Raft. PG WAL хранит bytes; consensus log — term/index/operation, LSN/TLI и optional values. Metadata содержит term/vote/configuration/commit/purge. SQL исполняет PG; consensus process добавляет descriptor flushed WAL под WAL-term lock после проверки leadership. Последовательный index не взаимозаменяем с record-end LSN.

Исходники: [src/include/polar_dma/consensus_log.h:31–86](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86), [src/backend/polar_dma/consensus_repl.c:1338–1415](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1415).

## ACK физических bytes и барьер PG

Walreceiver follower fsync-ит WAL, затем публикует ConsensusSetXLogFlushedLSN. Batch adapter вызывает ConsensusLOGAppend(flush=false,check_lsn=true), ждёт physical term/LSN/TLI, затем ConsensusLOGFlush. Partial append возвращает фактический index и appenderror; failed flush вызывает abort. Leader appendWithCheck фактически передаёт check_lsn=false и зависит от producer flushed-point. Core XLogFlush вызывает polar_dma_xlog_commit в critical section; failed wait завершает процесс, не выдаёт SQL ACK. В обычной synchronous xact ветке барьер предшествует CLOG marking, а не только reply. Mock-start, cache, duplicate и log-only ветки ещё требуют полного proof ancestry/durability.

Исходники: [src/backend/replication/walreceiver.c:1468–1492](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1492), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:190–273](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L273), [src/backend/polar_dma/consensus_log.c:662–680](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L662-L680), [src/backend/polar_dma/consensus_repl.c:1517–1593](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1593), [src/backend/access/transam/xlog.c:13789–13828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13828), [src/backend/access/transam/xact.c:1301–1316](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1301-L1316).

## Новая находка: metadata flush не является durable sync

Paxos onRequestVote задаёт votedFor_, вызывает setMetaData(keyVoteFor), затем возвращает granted; adapter направляет term/vote в ConsensusMetaSetInt64(...,true). consensus_meta_flush_internal считает CRC, открывает consensus_meta O_RDWR|O_CREAT, пишет и закрывает. В пути нет fsync/fdatasync/O_SYNC, temp replacement или directory sync. Caller игнорирует результат setMetaData, однако ConsensusMetaSetInt64 вызывает abort при обнаруженной ошибке write/close. Fail-stop не заменяет отсутствующий fsync. Поэтому durable-before-vote отсутствует в проверенном пути на обычной FS, несмотря на имя flush. Координатор независимо перепроверил. Это source finding, не power-loss experiment и не оценка закрытых продуктов/специальных storage guarantees.

Исходники: [src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc:1390–1417](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1417), [src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc:330–366](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L330-L366), [src/backend/polar_dma/consensus_log.c:1763–1828](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828), [src/backend/polar_dma/consensus_log.c:1903–1991](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1991).

## Crash, recovery и пределы обслуживания

Выведенный сценарий: дать vote после close, потерять питание до persistence page cache, восстановить предыдущую valid metadata, дать другому candidate голос в том же term. Torn in-place update может вместо этого дать CRC failure и остановить startup: fail-stop availability отличается от восстановления старого valid state. Runtime reproduction ещё нет. Startup recovery ждёт consensus positions, учитывает received/committed TLI, выключает receiver и обрезает divergent WAL; promotion ждёт consensus и согласует minRecoveryPoint. Hooks реальны, но не доказывают undo произвольного divergent heap. Полные configuration/learner admission, purge/backup boundary, restart reconciliation metadata, SQL freshness и client dedup остаются неполными. X-Paxos оценивается по собственному контракту, не автоматически по Raft joint-consensus.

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
| Q6 | Term lifecycle X-Paxos; proof неполон |
| Q7 | Core DMA вместо Raft rmgr |
| Q8 | Term/index consensus log |
| Q9 | Purge/meta и PG recovery; snapshot proof неполон |
| Q10 | Numeric check есть; ancestry частично |
| Q11 | Core hooks; proof страниц частичен |
| Q12 | Bound не измерен |
| Q13 | Стоимость repair не измерена |
| Q14 | Обычный consensus WAL flush до CLOG; все buffer/checkpoint page-persistence paths не доказаны. |
| Q15 | Bootstrap learner/data не завершён |
| Q16 | Core flush barrier установлен |
| Q17 | Полный SQL ReadIndex proof отсутствует |
| Q18 | Publication proof частичен |
| Q19 | Lock/conflict proof неполон |
| Q20 | Recovery consensus gate; пробел term persistence |

## Проверки и незавершённое

Native PostgreSQL/libconsensus build, cluster и power-loss tests не запускались. Содержательная runtime-проверка требует этого patched PG fork и native X-Paxos/DMA dependencies; Cargo не относится к сборке. Отсутствие metadata fsync установлено по adapter/caller source; power-loss сценарий не выполнен. Alternate append modes и полный physical bootstrap/rejoin разобраны частично.

[Краткое досье и ранее проверенные источники](README.ru.md).
