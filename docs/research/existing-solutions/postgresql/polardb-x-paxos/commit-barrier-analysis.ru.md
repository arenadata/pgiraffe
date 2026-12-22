# PolarDB X-Paxos: Барьер консенсуса, PostgreSQL и восстановление

[English](commit-barrier-analysis.md) | Русский

**Основание:** статический source review, 2026-12-22; `92b47e57851bb29b58d3b5afb6c44751588122be`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

<a id="mechanism"></a>
## 1. Концептуальный механизм

**На writable DMA data-node path `XLogFlush` ждёт соответствующий consensus LSN.** Локальный WAL flush публикуется DMA producer; producer под WAL-term lock проверяет leader и добавляет descriptor сохранённой позиции. Follower должен иметь physical WAL прежде, чем descriptor считается устойчиво принятым. PG streaming recovery отдельно ждёт согласованную историю; local/archive и initialization имеют собственные условия. [Fast path][xlog-fast], [normal return][xlog-end], [producer][producer], [ACK adapter][adapter].

```text
PG SQL → WAL bytes → local WAL flush → flushed LSN/TLI
 → DMA / X-Paxos descriptor → peer physical-WAL check + descriptor flush
 → consensus committed position → XLogFlush returns
 → terminal transaction status → ProcArray exit → client reply
```

Это обычный data-node path при включённом DMA, исправном storage и соответствующем synchronous transaction path. Устойчивость term/vote ниже имеет отдельный установленный пробел; схема не является полным safety proof.

## 2. Журналы и позиции

| Состояние | Содержимое | Отдельная обязанность |
| --- | --- | --- |
| PG WAL | Physical bytes данного fork | LSN/TLI и доступность нужного prefix |
| Consensus log | term/index/op + LSN/TLI либо variable payload | Descriptor должен ссылаться на правильные bytes |
| consensus_meta | term/vote/config/commit/purge/mock state | Crash-safe term/vote persistence |
| PGDATA | Pages, CTS/CSN status, control/recovery state | Исправить последствия отвергнутой истории |

Обычная entry может описывать flushed position сразу для многих records. Fixed и variable operation types нельзя объявлять одним SQL command или полным WAL-record payload без проверки типа. Raft index не заменяет WAL LSN; численно больший timeline не доказывает ancestry. [Layouts][layout], [byte predicate][byte-check].

## 3. Цепочка physical bytes → ACK

Walreceiver вызывает `issue_xlog_fsync` и публикует `ConsensusSetXLogFlushedLSN`. Batch adapter добавляет entries с `check_lsn=true`, ждёт physical term/LSN/TLI и flush-ит consensus log перед возвратом. Partial append возвращает фактический index; failed log flush вызывает abort. Leader `appendWithCheck` фактически передаёт `check_lsn=false`, полагаясь на producer уже сохранённой позиции. Одно имя функции не описывает оба пути. [Receiver][wal-flush], [adapter][adapter], [physical check][byte-check], [append check][descriptor-check], [producer][producer].

Guard сравнивает physical term/LSN/TLI численно. Полное доказательство одинаковой ancestry и всех cache/duplicate/mock/logger ветвей не следует только из этого сравнения. Эти режимы нельзя включать в общий строгий ACK-контракт автоматически.


**Преобразование index → WAL LSN:** consensus loop читает entry для нового committed index, записывает `CommitIndexMetaKey`, затем публикует LSN/TLI через `ConsensusSetSyncedLSN`; только после этого будит PG waiters. Это отдельная стадия между engine commit index и завершением `XLogFlush`. Запись commit metadata использует тот же writer без обязательного sync; mapping не устраняет metadata durability gap. [Mapping][commit-lsn-map], [waiters][core-wait].


## 4. PG transaction, buffer и специальные пути

И fast path уже flush-нутого WAL, и normal return `XLogFlush` вызывают consensus wait для DMA data node. Это исключает обход барьера только по local flush cursor. Wait ведёт очередь PGPROC/condition variables; при его неуспехе core вызывает `_exit(1)`, а не отдаёт successful commit или обычный rollback. Исход клиенту может остаться неизвестным. [Fast path][xlog-fast], [normal][xlog-end], [wait queue][wait], [failure][wait-fail].

| Путь | Проверенная последовательность | Ограничение |
| --- | --- | --- |
| Ordinary synchronous COMMIT | WAL COMMIT → modified XLogFlush → terminal CTS/CSN → ProcArray | `off` может выбрать async path; debug CLOG отличается от default CTS |
| BM_PERMANENT FlushBuffer | XLogFlush(pageLSN) → smgrwrite | Recovery и все non-buffer paths требуют отдельного анализа |
| PREPARE | Mandatory XLogFlush → MarkAsPrepared → optional native SyncRep | Само ожидание DMA находится раньше SyncRep |
| COMMIT PREPARED | Mandatory XLogFlush → terminal status → SyncRep | Полный distributed GXACT protocol не сводится к этому caller |
| ABORT PREPARED | Mandatory XLogFlush → abort status → SyncRep | Не считать abort ordinary SQL доказательством physical undo |
| RelationTruncate | В данной версии XLogFlush обусловлен `fsm || vm` | Не универсальная защита любого truncate |

[COMMIT][commit], [ProcArray][procarray], [buffer][buffer], [prepare][prepare], [finish][finish], [abort][abort-prepared], [truncate][truncate].

Default fork включает `ENABLE_DISTRIBUTED_TRANSACTION`, а CLOG debug отключён. `CTSLogAssignCommitTs` помечает COMMITTING и назначает CSN ещё до записи COMMIT. В синхронной ветке terminal CTS публикуется после `XLogFlush`. Асинхронная ветка вместо этого вызывает `CTSLogSetCommitTs` с `XactLastRecEnd` как LSN-зависимостью, без этого ожидания; её нельзя включать в контракт «terminal status только после кворума». [Обе ветки][commit]. Поэтому «до барьера никакие transaction metadata не меняются» неверно. Все SLRU/checkpoint/bulk/table AM, temporary/unlogged и external tablespaces не получают общего доказательства из одного FlushBuffer. [Definitions][compile], [early caller][commit-early], [CTS][csn].

**LSN-зависимость async CTS прослежена до записи страницы.** `CTSLogSetCSN` сохраняет commit LSN в `group_lsn`; `CTSLOGShmemInit` передаёт массив групп в partitioned LRU. Его `LruPhysicalWritePage` находит максимальный валидный LSN страницы и вызывает `XLogFlush` до файловой записи. На writable DMA data node этот вызов снова включает consensus wait. Это установленная зависимость persistence конкретной CTS-страницы, а не задержка SQL-видимости/ответа async COMMIT и не общий proof всех SLRU или concurrent updates. [Setter][cts-lsn-update], [wiring][cts-lru-init], [page writer][cts-page-write].

## 5. Term/vote metadata: подтверждённая граница

`onRequestVote` присваивает votedFor и вызывает setMetaData перед reply. Adapter передаёт flush=true в `ConsensusMetaSetInt64`. Реальный `consensus_meta_flush_internal` вычисляет CRC, выполняет open(O_RDWR|O_CREAT), write, close; обязательного fsync/fdatasync/O_SYNC, temp replacement или directory sync в этой цепочке нет. Detected write/close error приводит к abort. Fail-stop при замеченной ошибке не заменяет stable-before-vote. [Vote][vote], [adapter][meta-adapter], [API][meta-api], [writer][meta-write].

Это source-derived ограничение ordinary-filesystem path. Потеря питания может оставить старое валидное состояние либо torn file с CRC failure; какой исход фактически наступит, здесь не испытывалось. Нельзя объявить остальные локальные guards полным доказательством Raft/X-Paxos safety при этой предпосылке.

## Уточнение: current-term certification и смена состава

Обычный `becameLeader_` формирует `kNop`; adapter задаёт нулевой position payload, а `replicateLog_` присваивает текущий term. Нулевой LSN наследует предшествующую позицию журнала. `tryUpdateCommitIndex_` берёт quorum match index и в обычном режиме требует `entry.term == currentTerm_`. Поэтому закреплённый current-term no-op может косвенно закрепить старый prefix — это конкретный механизм аналога Figure 8. При commit-dependency recovery используется отдельная ветвь; данный вывод её не сертифицирует. Это запись consensus log, не новый native PG WAL term-record. [Leader][engine-leader], [empty entry][engine-empty], [term assignment][engine-replicate], [commit guard][engine-commit].

Смена состава — сериализованная `kConfigureChange`, а не установленный нами old/new joint-majority протокол статьи. Один pending change хранит prepared index; timeout оставляет неопределённый исход и не означает rollback. Обычный commit рассчитывается по текущей `StableConfiguration`, затем применяется изменение состава. `CCAddLearnerAutoChange` сначала добавляет learner и после catch-up инициирует отдельное добавление member. Его match-index threshold не является proof готовности PGDATA. [Pending/wait][config-wait], [quorum][config-quorum], [apply][config-apply], [learner stages][config-add], [catch-up trigger][config-catchup].

## Уточнение: реальная sync-цепочка и ожидание

`ConsensusLOGFlush` вызывает consensus SLRU flush; тот пишет страницы и вызывает `pg_fsync` для segment fd. `pg_fsync` при `fsync=off` возвращает успех без системного fsync. Поэтому strict ACK предполагает `fsync=on`, устойчивый WAL transport и storage contract; имя flush недостаточно. Доказательство directory durability нового segment не следует из одного file fsync и остаётся отдельной границей. Для term/vote metadata это не скрытый sync: её writer использует другой путь open/write/close, а macro перенаправления open в `port.h` относится к WIN32. [Flush caller][log-sync], [SLRU][slru-sync], [segment write][slru-write], [GUC wrapper][fsync-switch], [platform wrapper][posix-open].

`ConsensusWaitForLSN(..., true)` повторяет timed condition wait, но интервал не является deadline операции. Пока postmaster жив, эта ветвь не прекращает ожидание по обычным QueryCancelPending/ProcDiePending. False после обнаруженной смерти postmaster ведёт к `_exit` в core caller. Следовательно, нельзя обещать пользователю обычную отмену COMMIT по таймауту SyncRep. [Wait loop][core-wait], [caller failure][wait-fail].

## 6. Recovery, fencing и аналог Figure 8

Streaming recovery вызывает consensus wait до чтения разрешённого участка; при leader/log switch останавливает receiver, при необходимости truncate-ит WAL и переключает источник. Promotion сверяет consensus boundary и minRecoveryPoint/backup state. Source показывает gates для конкретного пути, не универсальный page undo и не доказательство всех archive/local alternatives. [Caller][recovery-caller], [wait][recovery-wait], [state changes][recovery].

Postmaster на обработанном downgrade data node вызывает TerminateChildren(SIGQUIT), переводя состояние к restart. Это явное действие над PG, не просто смена роли в engine. Оно не означает мгновенную реакцию при паузе host или неполученном событии. [Postmaster][pm].

Аналог Figure 8: descriptor старого term и physical bytes рассматриваются совместно; копии старой позиции не дают произвольного права публиковать её. Новый consensus history должен согласоваться с received/committed/recovery state до promotion. Обычные no-op/current-term guards установлены выше; полный вариантный safety proof с metadata persistence gap и special modes остаётся открытым. Удаление WAL suffix не доказывает исправление уже изменённых PGDATA.


Recovery gate зависит от источника WAL: streaming ждёт commit; local/archive отдельно допускает checkpoint fetch и путь с ещё невалидным synced LSN. Это не универсальный запрет любого redo до consensus. [Local caller][recovery-local-entry], [initialization][recovery-local-init].


## 7. Состав, bootstrap и purge

Команды различают learner/follower, их преобразование, weight, vote request, normal/forced purge и single-node overrides. Это реальные API, но не полный физический bootstrap нового data node. Logger не становится полноценным кандидатом только по наличию WAL. [Dispatch][members], [command entry][command].

Consensus forward truncate ограничивает страницы/keep-size в обычном режиме; forced paths снимают часть ограничений. Retention descriptor log, actual WAL, base copy и independent election state должны согласовываться отдельно. Наличие команды purge не доказывает восстановимость нового или старого участника после удаления. [Purge][purge].


## Потеря quorum и доставка смены роли в PG

Engine имеет periodic check-quorum: если current epoch обогнал quorum ACK epoch, вызывается newTerm/stepdown, кроме debug override. Но engine role и кешированное DMA/PG state различны. `consensus_maybe_transit_state` не обязан немедленно отправить downgrade, когда нового leader ID/address ещё нет: обычная follower-ветвь требует известного нового лидера либо smart-shutdown условия. Лишь опубликованный state change проходит через `polar_signal_pm_state_change` к postmaster. Поэтому обработанный downgrade доказан, а «любая потеря quorum немедленно останавливает все старые SQL-сессии/чтения» — нет. [Engine timer][engine-check-quorum], [relay conditions][pg-role-relay], [signal][role-signal], [postmaster][pm].


[abort-prepared]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L2668-L2695
[adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L190-L275
[buffer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/buffer/bufmgr.c#L2714-L2755
[byte-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1595
[command]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2654-L2728
[commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1298-L1386
[commit-early]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1220-L1255
[compile]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/pg_config_manual.h#L328-L357
[csn]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L207-L252
[descriptor-check]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L654-L690
[finish]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L2580-L2628
[layout]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86
[members]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L2350-L2435
[meta-adapter]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L330-L366
[meta-api]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1763-L1828
[meta-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1903-L1995
[pm]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/postmaster/postmaster.c#L5256-L5324
[prepare]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/twophase.c#L1186-L1254
[procarray]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L2080-L2104
[producer]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1418
[purge]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L1120-L1172
[recovery]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13471
[recovery-caller]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12978-L13020
[recovery-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13491-L13545
[truncate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/catalog/storage.c#L266-L291
[vote]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1390-L1418
[wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772
[wait-fail]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13835
[wal-flush]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1495
[xlog-end]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L3090-L3108
[xlog-fast]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2952-L2984

[engine-leader]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1065-L1116

[engine-empty]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L166-L178

[engine-replicate]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1182-L1247

[engine-commit]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2717-L2778

[config-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L636-L735

[config-add]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L854-L885

[config-apply]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L180-L285

[config-quorum]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/configuration.cc#L40-L63

[config-catchup]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L2158-L2168

[log-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L755-L792

[slru-sync]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L830-L901

[slru-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_slru.c#L640-L705

[fsync-switch]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/storage/file/fd.c#L344-L368

[core-wait]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1687-L1772

[posix-open]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/port.h#L247-L256

[engine-check-quorum]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L3144-L3178

[pg-role-relay]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1191-L1327

[role-signal]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13564-L13629

[recovery-local-entry]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L12816-L12839

[recovery-local-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13304-L13329

[commit-lsn-map]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1484-L1508

[cts-lsn-update]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L425-L475

[cts-lru-init]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/ctslog.c#L741-L755

[cts-page-write]: https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/lru.c#L1136-L1186
