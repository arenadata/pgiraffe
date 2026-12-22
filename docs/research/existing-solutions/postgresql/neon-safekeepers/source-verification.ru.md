# Neon Safekeepers: статическая перепроверка

[English](source-verification.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

Шесть Analysis Questions и PGiraffe Q1–Q20 — разные списки. Q1–Q20 сохранены в architecture-analysis; они не являются обязательствами чужого продукта.

**Статусы:** К — установлено по коду; У — условно при предпосылках; Н — отсутствует в проверенном пути; О — недостаточно оснований. Статус относится к утверждению, не ко всему проекту.

| Вопрос / цепочка | Установленный ответ | Статус | Условия | Доказательства | Недостающее звено / граница |
| --- | --- | --- | --- | --- | --- |
| S01. Vote / stable term | Flush принятого WAL, сохранение term, затем reply; no_sync исключён. | К/У | no_sync=false; storage соблюдает flush/rename | [Code][vote] | Полная host-loss композиция control и WAL |
| S02. Suffix replacement | Проверка history/committed floor; pending truncate должен завершиться до append. | К/У | Проверены term/history; сохранён committed floor | [Code][elected] | Все restart interleavings сверх прослеженного pending retry |
| S03. Quorum / generation | Есть term-start qualification и joint quorum обоих наборов; полный controller sequence открыт. | К/У | Корректная generation; оба joint quorum набора | [Code][quorum] | Последовательность смены generation под контролем controller |
| S04. SQL publication | Native SyncRep ждёт после local transaction status; overrides/cancel существенны. | К/О | Primary PG16; sync wait включён и не отменён | [Code][pg-commit] | Полная композиция concurrent role-loss с SQL publication; другие PG versions |
| S05. Pageserver ingest | Batch writes предшествуют last_record publication; это не local disk durability. | К/У | Обычный committed stream; последовательный ingest | [Code][ps-batch] | SQL authority в композиции ingestion и read service |
| S06. Layer durability | File/directory sync предшествуют local layer publication; remote scheduling отдельно. | К/У | Успешные file и directory sync | [Code][ps-layer] | Remote install/reload и вся lifecycle-композиция; upload completion разобран в S16 |
| S07. Page reads | Page-version interval checks отличаются от SQL authority/snapshot proof. | К/О | Валидный request interval; доступный required LSN | [Code][ps-page] | Глобальная read authority: версии страницы недостаточно |
| S08. Donor retention | Hold защищает lifetime созданного context; ранний guard error до context не покрыт его Drop. | К/У | WAL-removal hold взят под shared timeline state | [Code][hold], [construction][hold-create], [Drop][hold-lifetime] | Remote/controller errors сверх времени жизни local hold |
| S09. Install / compute | Safekeeper durable install и compute basebackup различны; это не универсальный in-place repair. | К/У | Верные tenant/timeline, selected LSN и backup | [Code][compute] | Все control-plane варианты replacement/fencing |
| S10. Identity validation | Greeting проверяет ряд ID, но предупреждает/обновляет sysid mismatch; trust boundary должен быть явным. | К/О | Доверенная граница proposer/configuration | [Code][identity] | Cluster-wide proof при разрешённом sysid warning/update |
| S11. Client retry / session | Proxy connection/cancel paths не дают SQL result dedup или live-session migration. | К/Н | Рассмотренные relay и cancellation paths | [Code][proxy] | В этом пути нет SQL dedup/live-session migration |
| S12. Native special paths | Полная 2PC/DDL/SLRU/bulk/tablespace и all-PG-version matrix не доказана. | О | PG16 gitlink; permanent SMGR отдельно от local fallbacks | [Code][smgr] | Все native DDL/SLRU/bulk/tablespace/version сочетания |
| S13. Cancellation outcome | Query cancel снимает wait с WARNING; обычный COMMIT completion остаётся возможным. | К/У | PG16; QueryCancelPending в SyncRep; без нового fatal error | [Wait][syncrep-exit], [completion][commit-completion] | Конкретные драйверы/сети не испытывались; это не quorum ACK |
| S14. Basebackup admission | Ordinary proposer проверяет стартовый LSN копии против выбранной history и отказывает при mismatch. | К/У | Указанные исключения sync/restart/promotion | [Guard][basebackup-guard] | Все действия controller после PANIC не прослежены |
| S15. Bootstrap availability | Основной sync feedback path ждёт все online nodes; есть empty-history/horizon и compute-status fast paths. | К/У | Sync-safekeepers дошёл до feedback completion loop | [Condition][sync-completion], [early exit][sync-fast-horizon], [zero history][sync-fast-zero], [compute][bootstrap-status] | Это не latency/RTO измерение и не правило любого SQL COMMIT |
| S16. Remote publication | Index completion даёт projected LSN; generation validation разрешает visible feedback. | К/У | Pageserver attachment generation; process_remote_consistent_lsn_updates включён; legacy отдельно | [Order][remote-order], [publish][remote-publish], [validate][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback] | Полный controller generation lifecycle и compute fencing не следуют из этого retention contract |

## Предпосылки и цепочки доказательства

Проверяются именно закреплённые версии и указанные режимы. Требуются корректная identity/configuration, исключённые режимы без sync для strict claim и storage, соблюдающий write/sync/rename contract. Условия ACK, публикации, ошибки и restart привязаны к отдельным путям, не к имени метода. Полные цепочки и настройки: [commit-barrier-analysis](commit-barrier-analysis.ru.md). Компоненты: [project-overview](project-overview.ru.md); процессы/потоки: [architecture-overview](architecture-overview.ru.md).

## Что усиливает текущий разбор

Расширена прежняя граница pageserver: прослежены batch→last_record, durable layer/directory→disk-consistent и отдельное scheduling remote index. Проверен donor WAL-removal hold и compute bootstrap на selected LSN. Это закрывает конкретные пробелы трассировки, но не полный SQL authority/remote failure proof. [Подробности](commit-barrier-analysis.ru.md), [batch][ps-batch], [layers][ps-flush], [donor][hold], [compute][compute].

## Границы и сохранённые результаты

Открытые пункты в таблице не закрыты наличием схемы или количеством строк Q1–Q20. Нужны указанные конкретные cross-store, concurrency, identity, publication или lifecycle доказательства. Численные latency/throughput/RTO не выводятся из исходников. Старые tests/logs не изменялись и не перезапускались; Figure 8 не отмечена выполненной. Отсутствие runtime observation не превращает работающий механизм в отсутствующий.

## Закреплённые PG forks

Main tree закрепляет четыре gitlink: PG14 `2155cb165d05f617eb2c8ad7e43367189b627703`, PG15 `2aaab3bb4a13557aae05bb2ae0ef0a132d0c4f85`, PG16 `a42351fcd41ea01edede1daed65f651e838988fc`, PG17 `1e01fcea2a6b38180021aa83e0051d95286d9096`. Полная отдельная source-копия и native traces получены для PG16; PG14/15/17 не считаются проверенными этим сопоставлением. Gitlink refs сверены локально; никаких submodule update/build не выполнялось.

## Источники и протокол

Pinned source: [neondatabase/neon](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). Raft.pdf используется для сравнения обязанностей (§5–§8), не для переименования другого протокола в Raft. Source inventory закреплён в общем [manifest](../source-manifest.json).
PG16 dependency исследована по отдельной полной копии исходников закреплённого gitlink; native traces ограничены указанными функциями. Старые selected-file observations дополнены; PG14/15/17 и Lakebase/Hadron variants не приравниваются к этой трассе.


## Независимый аудит: что изменилось

Уточнены cancel/COMMIT outcome, term-start boundary без обязательного native WAL no-op и basebackup-LSN admission guard. Hold release ограничен созданным context; ранний cleanup gap назван явно. Досье пригодно для сравнения WAL/storage/compute разделения. Полный controller generation/fencing и SQL authority contract ещё не доказан.

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[identity]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1000-L1046
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[ps-layer]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5390-L5435
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
[vote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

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

[remote-generation-sql]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/persistence.rs#L840-L869
