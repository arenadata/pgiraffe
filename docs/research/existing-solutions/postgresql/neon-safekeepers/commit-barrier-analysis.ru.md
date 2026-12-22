# Neon Safekeepers: Барьер консенсуса, PostgreSQL и восстановление

[English](commit-barrier-analysis.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

<a id="mechanism"></a>
## 1. Как разрешается дальнейшее продвижение

**Safekeepers удостоверяют устойчивый WAL, а PG ожидает quorum через SyncRep feedback.** SQL уже исполняется на compute. Pageserver получает отдельно ограниченный WAL и применяет его в свою versioned FSM; это не replay обычного PG standby. [Quorum][quorum], [feedback][feedback], [sender cap][send].

```text
PG SQL → WAL → walproposer → safekeeper write/record/flush
 → quorum LSN (current term-start qualified)
 → PG ProcessStandbyReply → native SyncRep wake → SQL COMMIT reply
  (успешная quorum-ветвь; cancel/settings bypass рассмотрены ниже)

committed WAL → pageserver ingest → last_record_lsn
 → durable layer files/directory → disk_consistent_lsn → scheduled remote uploads/index
```

## 2. Состояния журнала

| Позиция | Владелец и смысл | Не означает |
| --- | --- | --- |
| write / write_record / flush LSN | Local safekeeper storage | Quorum или SQL apply |
| quorum commit LSN | Walproposer, с term-start qualification | Pageserver уже сохранил слои |
| safekeeper commit LSN | min(полученный certificate, local flush) | Полностью синхронное сохранение каждого certificate в control file |
| last_record_lsn | Ingested pageserver history | Данные уже на устойчивом диске |
| disk_consistent_lsn | Локальные durable layers | Remote upload/index завершены |
| projected / visible remote LSN | Uploaded index / generation-validated feedback | Не одно событие и не SQL authority |
| Safekeeper membership generation | Конфигурация voters / joint sets | Не является pageserver attachment generation |
| Pageserver attachment generation | Storage controller / remote retention validation | Не выбирает SQL proposer или voters safekeepers |

Term, generation, tenant/timeline и PG timeline — разные поля. Одно сообщение может не совпадать с WAL record; transport chunk, record-aware flush и certificate различаются. [Storage startup][wal-open], [append][append], [pageserver batch][ps-batch], [layer flush][ps-flush].

## 3. Vote, append, commit и ошибки

Vote сначала flush-ит принятый WAL и сохраняет больший term до reply. Elected выбирает общую history, не позволяет truncate ниже committed LSN; physical truncate помечает pending, синхронизирует файл и лишь затем разрешает append. При ошибке хвост не объявляется готовым к записи; boot снова требует reconcile. [Vote][vote], [elected][elected], [truncate][truncate].

Control persistence использует partial file и durable rename с sync, кроме `no_sync`. Startup syncfs перед WAL service закрывает отдельную предпосылку чтения end-of-WAL. ACK без требуемого flush и batched no-flush сообщения не равнозначны stable-storage vote/ACK. [Control][control], [rename/sync syscalls][control-syscalls], [startup][startup], [append][append].

Walproposer не учитывает flush ниже `propTermStartLsn`; generation joint config берёт quorum каждого набора и минимум результатов. Это аналог current-term certification, а не повод приписать протоколу все Raft rules. Commit certificate может сохраняться реже WAL: после restart наличие принятого suffix не означает, что весь suffix стал committed. [Quorum][quorum], [append][append].

## 4. PG COMMIT и настройки

В закреплённом PG16 ordinary path: COMMIT WAL → XLogFlush → TransactionIdCommitTree → SyncRepWaitForLSN → ProcArray exit. Feedback walproposer сообщает quorum в write/flush; apply берётся из pageserver disk-consistent feedback. Это не quorum-gate в самом local XLogFlush. [PG commit][pg-commit], [ProcArray][pg-procarray], [feedback][feedback].

`local/off`, неподходящий standby configuration или native cancel/terminate меняют ожидание. Promotion tools явно устанавливают `synchronous_standby_names=walproposer`, но это не запрет всех session overrides. Поэтому «любой SQL COMMIT всегда равен quorum» не установлено. `remote_apply` относится к pageserver durability, не redo другого SQL PostgreSQL. [Settings][pg-settings], [cancel][pg-cancel], [promotion config][promote].

Local native state может обновиться до quorum. Для permanent relations Neon SMGR хранит долгоживущие данные иначе, чем обычный local PGDATA; temporary/unlogged идут через md.c. Нельзя из отсутствия heap у safekeeper вывести отсутствие всех speculative effects у compute или всех нестандартных AM/2PC путей. Полный native 2PC/DDL/SLRU/bulk matrix и external tablespace contract остаются не сертифицированными этим разбором. [Storage split][smgr], [PG commit][pg-commit].

**Отмена не равна abort.** В данном PG16 fork QueryCancelPending снимает SyncRep wait с WARNING, не откатывает уже локально committed transaction и не выключает обычный вывод результата. После cleanup возможен обычный CommandComplete; его нельзя безусловно трактовать как quorum certificate при такой отмене. ProcDiePending отличается: он снимает wait и устанавливает DestNone. Драйверы и сетевой результат здесь не испытывались. [Wait exits][syncrep-exit], [COMMIT caller][pg-commit], [completion path][commit-completion].

## 5. Pageserver: apply, публикация и чтение страницы

WAL connection запрашивает обычный START_REPLICATION; sender различает Commit и Flush watcher. Recovery stream до flush предназначен для history repair, а не обычного materializer. Полученный status commit LSN сам по себе не публикует page state. [Receiver][ps-connect], [watchers][send], [mode selection][stream-mode], [term guard during read][stream-term], [ingest][ps-ingest].

`DatadirModification::commit` берёт timeline writer, пишет batch и deletions, затем `finish_write` продвигает last_record_lsn. Это порядок публикации префикса в собственной page FSM, не SQL COMMIT и не доказательство атомарности всего межкомпонентного пути. Flush frozen layer создаёт файл, синхронизирует inode и каталог, меняет layer map, продвигает local disk-consistent LSN и планирует upload слоёв/index. Remote completion — следующий этап; имя schedule не означает завершённую публикацию в object store. [Batch][ps-batch], [ingest publication][ps-publish], [file/directory sync][ps-layer], [flush/upload ordering][ps-flush].

Page service использует `request_lsn` и `not_modified_since`; ожидание может определяться границей необходимого изменения, а не буквальным ожиданием всех WAL bytes до request LSN. Это проверка версии страницы, не ReadIndex перед каждым SQL SELECT. SQL snapshot/authority и superseded compute требуют отдельного контракта. [Page request][ps-page], [compute-side interval][page-lsn].


**Remote publication имеет ещё две границы.** Здесь generation — attachment generation tenant shard в storage controller, а не membership generation safekeepers. Upload queue не позволяет index обогнать upload/delete слоя, на который ссылается публикуемый или active index; index uploads сериализованы. Worker повторяет failed upload и после успешного index upload обновляет clean index/projected remote LSN под queue mutex. При generation-aware режиме и включённой обработке LSN updates это ещё не visible LSN: DeletionQueue проверяет generation через controller, который сравнивает её с памятью и сохранённой записью БД. Лишь положительный результат обновляет visible slot; stale/missing generation не публикуется. Safekeeper feedback использует visible LSN. Legacy `generation=None` публикует сразу; отключённая обработка updates не продвигает visible frontier этим путём. Это конкретная защита remote-retention frontier, не fencing SQL compute. [Queue dependencies][remote-deps], [ordering][remote-order], [upload][remote-upload], [retry][remote-retry], [publication][remote-publish], [validation][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback].


## 6. Bootstrap, retention и membership

Compute Primary синхронизирует safekeepers, получает выбранный LSN и берёт basebackup pageserver. Replica не должна выполнять тот же primary sync, поскольку он может вытеснить живого proposer. Создаётся новый локальный PGDATA; это не in-place undo прежнего compute. [Prepare][compute], [sync subprocess][sync-sk], [basebackup][basebackup].

Safekeeper pull имеет отдельный temp-validate-sync-publish install. Donor под shared lock выбирает диапазон и ставит `wal_removal_on_hold` до streaming, не позволяя GC убрать нужные сегменты; context снимает hold по завершении. Обычный horizon ограничен persisted remote/backup/commit и local flush. Эти пути усиливают доказательство retention, но не закрывают все controller races и remote-object failures. [Donor pin][hold], [pull][pull], [install][install], [durable publication][install-files], [horizon][horizon], [offload][backup].

Membership switch локально сохраняет более высокую generation; proposer quorum умеет joint sets. Локальный switch/restore не доказывает правильную последовательность всех административных old→joint→new действий. Greeting проверяет tenant/timeline/segment size, но ненулевой system ID mismatch предупреждает и обновляет; это не строгий reject любого чужого sysid. [Generation][membership], [greeting][identity], [quorum][quorum].

## 7. Аналог Figure 8

До current-term threshold старая history может оставаться accepted, но не final. Новый proposer выбирает совместимый prefix и до append очищает неподтверждённый WAL suffix. Если certificate закрепил текущий term-start, принятый prefix нельзя заменить допустимым выбором истории. Это условное рассуждение при корректном quorum/identity/storage; буквальные Raft indexes и no-op здесь не предполагаются. [Election/history][elected], [quorum threshold][quorum]. Потерянный ответ compute и принятие WAL кластером остаются разными событиями.

### Дополнительные native PG16 paths

| Путь | Source chain | Что можно заключить |
| --- | --- | --- |
| PREPARE | Mandatory XLogFlush → MarkAsPrepared → SyncRep(false) | Local prepared state появляется до отдельного quorum wait |
| COMMIT PREPARED | Mandatory XLogFlush → CommitTree → SyncRep(true) | Local CLOG update не является новым quorum certificate |
| ABORT PREPARED | Mandatory XLogFlush → abort status → SyncRep(false) | Отдельный outcome path; не считать SQL rollback физическим undo |
| SLRU | group_lsn проверяется при наличии; CommitTs имеет 0 groups | Не все metadata writes ждут quorum feedback |
| Permanent SMGR write | neon_wallog_page → local file cache; md.c для local/unlogged build и debug | Это не отправка произвольной страницы в remote pageserver до WAL consensus |

[PREPARE][native-prepare], [finish][native-finish], [abort][native-abort], [SLRU][native-slru], [CommitTs init][native-commit-ts], [write branches][smgr-write]. Полные semantics prepared-state restoration, всех AM и index-build переходов требуют отдельного end-to-end доказательства. Таблица устанавливает callers и границы, не объявляет эти случаи выполненными тестами.


## Уточнение election/basebackup contract

`VotesCollected` выбирает donor по last-log term, затем flush LSN среди нужных проголосовавших наборов. `ProcessPropStartPos` добавляет `(new term, donor flush LSN)` в term history. Порог ACK — `flushLsn >= propTermStartLsn`; это не требование создать и закрепить отдельный native WAL no-op. В sync-safekeepers режиме возможны пустые AppendRequest без новых WAL records. [Vote/donor selection][vote-selection], [history/boundary][basebackup-guard], [empty recovery messages][empty-recovery], [quorum][quorum].

До обычной генерации WAL стартовый LSN basebackup после поправки на WAL page header должен совпасть с выбранной границей. Несовпадение вызывает PANIC с ожиданием новой basebackup. Исключения перечислены в коде: sync-safekeepers, replica promotion и повтор walproposer в собственном ранее избранном term. Это конкретный отказ от продолжения несовместимого compute, не доказательство всех действий внешнего controller. В основном feedback completion path sync-safekeepers ждёт persisted commit feedback от всех кажущихся online safekeepers, а не только минимального quorum; ранние выходы описаны ниже. [Guard][basebackup-guard], [completion condition][sync-completion].

## Уточнение lifetime retention hold

В resident snapshot `wal_removal_on_hold` — один bool, а не счётчик; concurrent snapshot отклоняется. После создания SnapshotContext его Drop планирует асинхронное снятие hold. Между установкой bool и созданием context находится fallible/await `wal_residence_guard`; его ошибка или прерывание до construction не покрыты этим Drop. Поэтому прежнее описание автоматического release относится к созданному context, а не ко всем ранним выходам. Это конкретная cleanup-граница, не установленная потеря WAL. [Set/create][hold-create], [Drop][hold-lifetime], [guard errors][hold-guard-error], [GC guard][hold-removal].

## Условия synchronous_commit в этой интеграции

| Режим | Что ждёт ordinary WAL-writing COMMIT |
| --- | --- |
| off | Может выбрать async local path; quorum не обязателен для завершения |
| local | Local XLogFlush; без SyncRep quorum wait |
| remote_write / on | Synthetic write/flush feedback в обоих случаях означает safekeeper quorum durability |
| remote_apply | Дополнительно ждёт apply feedback — disk-consistent LSN pageserver, не redo другого SQL PG |

Таблица предполагает effective standby configuration, max_wal_senders и отсутствие отмены wait. WAL transport остаётся тем же; меняется условие ожидания. [Native request/mode][sync-request], [mode assignment][sync-mode], [synthetic feedback][feedback].

**Resident snapshot consistency:** donor может включать accepted WAL до flush, а не только committed prefix. Перед `ar.finish()` проверяются неизменность acceptor term и last-log term; ошибка не завершает архив успешно. Retention hold защищает наличие segments, а этот term check — согласованность передаваемой history; это разные обязанности. Offloaded snapshot имеет отдельный путь. [Stream completion][snapshot-complete], [term check][snapshot-term].


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[backup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_backup.rs#L404-L467
[basebackup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1311-L1375
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[control]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/remove_wal.rs#L1-L33
[identity]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1000-L1046
[install]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[native-abort]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L2428-L2451
[native-commit-ts]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/commit_ts.c#L517-L528
[native-finish]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L2350-L2376
[native-prepare]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/twophase.c#L1190-L1249
[native-slru]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/slru.c#L854-L898
[page-lsn]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L590-L711
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[pg-procarray]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L2285-L2295
[pg-settings]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L171-L195
[promote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L87-L105
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-connect]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L251-L285
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[ps-ingest]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L312-L515
[ps-layer]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5390-L5435
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[ps-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L4873-L4890
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
[smgr-write]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1598-L1680
[startup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500
[sync-sk]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1507-L1545
[truncate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598
[vote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088
[wal-open]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224

[vote-selection]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1164-L1240

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[empty-recovery]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1295

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[stream-mode]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L510-L526

[stream-term]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L840-L857

[control-syscalls]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/libs/utils/src/crashsafe.rs#L148-L168

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[hold-guard-error]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timeline.rs#L931-L990

[hold-removal]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timeline_manager.rs#L554-L578

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362

[sync-request]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/include/replication/syncrep.h#L16-L25

[sync-mode]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L1127-L1143

[snapshot-complete]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L167-L217

[snapshot-term]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L415-L435


**Bootstrap sync имеет ранние выходы.** Ожидание persisted commit от всех кажущихся online safekeepers относится к `HandleSafekeeperResponse`, когда sync доходит до этого цикла. `ProcessPropStartPos` завершает sync при пустой истории; `HandleElectedProposer` завершает его при `truncateLsn == propTermStartLsn` без нового all-online раунда. Кроме того, compute до запуска sync может принять fast status-check: quorum ответов должен иметь одинаковые `commit_lsn == flush_lsn`. Этот status-check не читает term/generation из ответа и сам по себе не доказывает joint-configuration transition. [Zero history][sync-fast-zero], [horizon][sync-fast-horizon], [compute check][bootstrap-status], [predicate][bootstrap-status-check].

[sync-fast-zero]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1340-L1360

[sync-fast-horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1270

[bootstrap-status]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1413-L1486

[bootstrap-status-check]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/sync_sk.rs#L54-L98

[remote-deps]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/upload_queue.rs#L204-L234

[remote-order]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/upload_queue.rs#L513-L558

[remote-upload]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2235-L2252

[remote-retry]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2303-L2344

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185

[remote-controller]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/service.rs#L2535-L2603

[remote-feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L542-L559

[shard-gap]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5087-L5115

[remote-generation-sql]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/persistence.rs#L840-L869
