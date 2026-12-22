# polardb/PolarDB-for-PostgreSQL

**Независимая перепроверка:** установлены current-term `kNop`/commit guard и сериализованный membership protocol. Descriptor sync прослежен до GUC-зависимого `pg_fsync`; обычная отмена `flush=true` wait не завершает COMMIT как SyncRep. Отсутствие term/vote durable sync подтверждено повторно. [Цепочки и условия](commit-barrier-analysis.ru.md).

**Глубокая перепроверка, 2026-12-18:** Обычная цепочка durable WAL → descriptor ACK прослежена по source. Критическое уточнение: term/vote metadata flush не имеет fsync в проверенном пути на обычной FS; detected write errors вызывают abort. Alternate modes и полный repair/bootstrap требуют дальнейшей проверки.

**Уточнение глубокого разбора:** metadata `flush` для term/vote пишет и закрывает файл без fsync; detected I/O errors вызывают abort. Durable-before-vote в этом пути не обеспечен на обычной FS; source-derived power-loss сценарий ещё не воспроизведён. [Трасса](architecture-analysis.ru.md).

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`92b47e57851bb29b58d3b5afb6c44751588122be`](https://github.com/polardb/PolarDB-for-PostgreSQL/tree/92b47e57851bb29b58d3b5afb6c44751588122be). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/polardb--PolarDB-for-PostgreSQL`. Исходники проекта не изменялись.

## Scope: публичная X-Paxos/DMA линия
Branch содержит vendored X-Paxos и глубокие DMA hooks PG. Это не закрытый Enterprise shared-storage Parallel Raft. Сохраняем различие и [исследование коллеги](../../polardb.md). Прицельный source review без patched-PG/libconsensus build/tests/services.

## WAL + consensus position log
`ConsensusLogEntry` содержит term/index/op, **LSN/timeline**, optional variable payload/offset, CRC. `ConsensusMetaHeader` — term/vote/configuration/commit/purge. Physical WAL отделён. [Представление](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86). Consensus process берёт WAL-term lock, проверяет leader и добавляет newly flushed point в X-Paxos. Consensus index и LSN — разные координаты. [Append](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1415).

На writable DMA data-node path native `XLogFlush` вызывает `polar_dma_xlog_commit`: critical-section wait `ConsensusWaitForLSN(record,true)`. При failed wait процесс выходит, не подтверждает/не abort будто distributed outcome известен. [Wait/error](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13828), [call sites](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2960-L2987). Это core modification, не настройка synchronous_standby_names.

## Recovery/promotion
Streaming recovery содержит consensus wait/state change; local/archive имеет отдельные checkpoint/initialization ветви, отслеживает committed/received/timeline, останавливает receiver при leader change и truncate WAL при divergence. Promotion ждёт consensus boundary, minRecoveryPoint согласуется с committed pointer. [Divergence](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13399), [promotion](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13404-L13471). Repair/promotion нельзя вывести из одного Raft callback. Но безопасность всех speculative pages/visibility ещё требует полного recovery/publication audit.

Native WAL generation/walsender/receiver/recovery переиспользуются с изменениями. SQL уже исполняется при порождении WAL. Consensus payload преимущественно position metadata, не duplicate WAL: **ACK позиции нужно связать с durable bytes на каждом учитываемом узле**. Обычная связь прослежена ниже; глубокая трасса установила отсутствие term/vote metadata fsync, а alternate modes/state transitions остаются частичными. Index нельзя подменять LSN/TLI.

## Lifecycle/клиент/PGiraffe
Есть engine membership/learners/purge metadata, но PG base copy, retention, restart/rewind — отдельные протоколы. X-Paxos нельзя автоматически приписать Figure 2 current-term/joint consensus. SQL serial dedup/session migration/полный linearizable-read contract здесь не установлены.

Q1–Q4/Q8–Q10/Q13–Q17/Q19: публичный пример PG WAL с отдельным consensus-position log и core flush/recovery hooks. Обычная follower byte/descriptor ACK chain прослежена; durable sync term/vote отсутствует в проверенном metadata path. Остались alternate append modes, полные ancestry/repair/bootstrap, все publication variants и client outcomes. Рейтинг надёжности и полная certification engine из этого не следуют.

## Перепроверка: как position entries связаны с WAL bytes

В обычном follower append прослеживается цепочка: `XLogWalRcvFlush` делает fsync WAL и публикует `ConsensusSetXLogFlushedLSN`; batch adapter X-Paxos вызывает `ConsensusLOGAppend(...,flush=false,check_lsn=true)`, затем `ConsensusLOGFlush`. `ConsensusLOGAppend` ждёт локальные physical term/LSN/timeline до принятия descriptor. Ошибка batch append останавливает обработку, ошибка flush вызывает abort. Engine возвращает фактический appended index и ставит `appenderror` при неполном append. [WAL flush](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1492), [adapter](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L225-L267), [проверка bytes](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L662-L680), [ответ](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1904-L1930).

Теперь установлен конкретный механизм связи bytes/position; раньше она была описана преимущественно как незакрытая обязанность. Доказательство остаётся **частичным**: тот же контракт нужно проверить для duplicate/cache/mock/log-only paths, смены роли и восстановления после ошибок. Leader `appendWithCheck` намеренно передаёт `check_lsn=false` и опирается на producer уже flushed point. Численные term/LSN/TLI сами по себе не доказывают родство истории. Цикл ожидания и обработку ошибок adapter нужно испытывать отдельно. [Проверки](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1593), [leader adapter](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L270-L273).

В обычной синхронной commit-ветке consensus wait внутри `XLogFlush` предшествует terminal CTS/CSN status по умолчанию; CLOG marking — условный debug path. Ранний COMMITTING/CSN assignment до COMMIT WAL не является terminal commit. Это сильнее задержки ответа клиенту, но не доказывает безопасность всех async/checkpoint/recovery paths. [Порядок commit](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1301-L1316).

## Доступность и лицензия

- `polardb/PolarDB-for-PostgreSQL`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/LICENSE).

## Полное досье: статический разбор 2026-12-22

Подготовлены RU/EN пары по общей рамке шести вопросов и продуктовым принципам. Это source analysis; новые сборки/тесты/эксперименты не выполнялись. Ранее сохранённые артефакты и даты не меняются.

**Публичный PolarDB X-Paxos/DMA связывает физический WAL PostgreSQL с отдельным consensus-position log и ожиданием внутри ядра.** В отличие от payload-ledger Dirac, обычная consensus entry указывает WAL LSN/TLI: ACK обязан удостоверять соответствующие physical bytes. Исследуется конкретный PG11.2-based fork с X-Paxos v1.9.9.8, не закрытый Parallel-RAFT.

- [project-overview](project-overview.ru.md)
- [analysis-brief](analysis-brief.ru.md)
- [architecture-overview](architecture-overview.ru.md)
- [architecture-analysis](architecture-analysis.ru.md)
- [commit-barrier-analysis](commit-barrier-analysis.ru.md)
- [source-verification](source-verification.ru.md)
- [user-experience](user-experience.ru.md)
- [admin-experience](admin-experience.ru.md)
- [design-takeaways](design-takeaways.ru.md)
