# neondatabase/neon: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `fa504217c61bbcaf5c512d75830564541f917f8f`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и состояние

Paxos-производный WAL acceptor/proposer протокол, не vanilla Raft. Compute исполняет SQL PG; walproposer передаёт physical WAL safekeeper; pageserver материализует committed history. Устойчивый control file хранит term/generation/history и horizons отдельно от WAL. no_sync выключает durability и исключается из гарантии durable quorum. Точная зависимость PostgreSQL16 — gitlink a42351fcd41ea01edede1daed65f651e838988fc; ранее были загружены отдельные файлы, теперь доступна отдельная полная копия исходников этой ревизии; сборка не выполнялась.

Исходники: [safekeeper/src/control_file.rs:195–230](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

## Голос, ancestry и restart

Vote flush-ит полученный WAL, сохраняет больший term до reply и возвращает term history с durable end. Elected проверяет общую history и запрещает truncation ниже committed LSN; physical truncate выполняется до принятия/сохранения history proposer. PhysicalStorage::new сканирует valid end-of-WAL от persisted commit boundary, выставляет flush по найденному концу при условии startup directory fsync и начинает с pending truncation. truncate_wal сбрасывает volatile cursors, ставит pending, удаляет поздние segments, обнуляет suffix, sync-ит файл, затем снимает pending. При ошибке writes запрещены; startup вновь ставит pending, Elected очищает его перед Append. Прерванная truncation повторяется, dirty suffix не считается чистой целью append. Это защищает WAL storage, не heap compute после replay отвергнутого suffix.

Исходники: [safekeeper/src/safekeeper.rs:1052–1088](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [safekeeper/src/safekeeper.rs:1134–1259](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259), [safekeeper/src/wal_storage.rs:165–224](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224), [safekeeper/src/wal_storage.rs:526–598](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598).

## Append, commitment и materialization

Append проверяет generation/term/последовательную позицию до записи; flush-required reply следует после storage flush. Пакетный no-flush ingestion отличается от durable feedback. update_commit_lsn берёт max известного сертификата, затем min(local flush); пересечение cached term_start принудительно flush-ит control, иначе persisted commit может отставать до периодического сохранения. Restart восстанавливает accepted WAL за старым сертификатом и узнаёт commitment снова. Proposer quorum игнорирует feedback ниже начала текущего term; joint generation считает оба quorum и берёт минимум. Обычный WAL sender ограничен commit_lsn; recovery serving может выдавать flush_lsn для repair протокола. Это разные consumers.

Исходники: [safekeeper/src/safekeeper.rs:1262–1385](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385), [pgxn/neon/walproposer.c:1988–2035](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035), [safekeeper/src/send_wal.rs:707–735](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## Видимость PG, чтения, состав и клиенты

walprop_pg_process_safekeeper_feedback преобразует quorum commitLsn в write/flush; pageserver disk_consistent_lsn — в apply. ProcessStandbyReply освобождает native SyncRep waiters, promote задаёт walproposer как synchronous standby. Обычный синхронный commit PG16 ждёт до ProcArrayEndTransaction. Это не SQL ReadIndex запроса и не proof для отменённых/выключенных ожиданий и старых snapshots. Дополнения ниже прослеживают selected-LSN compute/basebackup, стадии pageserver publication и retention hold; полные controller generation transitions, host-pause fencing и композиция SQL authority остаются открытыми. Граница этого proof не доказывает отсутствия функций в production Neon. Потерянный reply и identity SQL retry — отдельные клиентские обязательства.

Исходники: [pgxn/neon/walproposer_pg.c:2159–2203](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [compute_tools/src/compute_promote.rs:90–105](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| Control; safekeeper | Durable rename кроме no_sync | Term/history/generation; stable | Control load; не SQL snapshot |
| WAL segments; storage | Flush ACK после sync | Sequential append; truncate выбранного suffix | find_end_of_wal; pending truncate |
| inmem commit_lsn; timeline | Periodic/control term-crossing flush | Монотонен в процессе | Restart возможен со старым persisted certificate |
| Материализация pageserver | Batch, local layer sync и remote upload — разные стадии | last_record → disk-consistent → remote consistency не одна запись | Selected-LSN bootstrap прослежен; полная remote/controller recovery композиция открыта |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Stable term → control file |durable rename кроме no_sync; установлено |
| Accepted WAL → flush ACK |установлено для normal path |
| Crash during truncate → pending flag |clean до writes; установлено |
| Commit certificate → pageserver |Serving cap, batch, layer/directory sync и remote scheduling прослежены; полный cross-service proof открыт |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Native WAL acceptor не меняет |
| Q2 | Byte LSN без Raft entry index |
| Q3 | Term history отдельно от TLI |
| Q4 | Control metadata, raw WAL и pageserver |
| Q5 | Record-aware durable end, транспорт bytes |
| Q6 | Quorum threshold начала term |
| Q7 | Raft rmgr не требуется |
| Q8 | Durable acceptor term history отдельно от native PG shared-memory term map. |
| Q9 | Control history/horizons; retention частично |
| Q10 | Общая history проверяется |
| Q11 | Acceptor режет bytes; compute repair отдельно |
| Q12 | Admission bound не измерен |
| Q13 | Стоимость не сравнивалась |
| Q14 | У acceptor нет heap; compute proof неполон |
| Q15 | Selected-LSN compute bootstrap и durable safekeeper pull прослежены; все controller/remote failure варианты не доказаны |
| Q16 | Связь с native SyncRep установлена |
| Q17 | SQL snapshot authority не установлена |
| Q18 | Batch → local layers → remote index completion → projected/validated-visible LSN прослежены; это не полный SQL authority proof. |
| Q19 | Read-lock/conflict анализ неполон |
| Q20 | Выбор term history и threshold текущего term |

## Проверки и незавершённое

Rust safekeeper/walproposer build, PostgreSQL compute cluster и power-loss tests не запускались. Runtime validation требует pinned Rust workspace и соответствующую patched PG dependency; ранее загружены selected PG16 files, не полный build. Rust/Cargo отсутствовали в PATH; isolated toolchain не установлен. Source normal/error/restart traces не заменяют pageserver/compute publication и membership fault tests.

[Краткое досье и ранее проверенные источники](README.ru.md).

Сопоставление со штатным PG: [эксперимент native SyncRep PG17.6](../experiments/native-syncrep-boundaries.ru.md) различает ProcArray wait, standby replay, cancellation и restart. Это отдельный эксперимент координатора на stock PG, не тест данной интеграции и не её версии PG.

## Bootstrap acceptor закрывает условие startup sync

Условие startup sync прослежено до start_safekeeper: кроме no_sync он открывает workdir и вызывает utils::crashsafe::syncfs до bind WAL service. Pull bootstrap пишет snapshot archive donor во временный timeline, разрешает только regular files, sync-ит каждый файл и temporary directory, проверяет control-file version/generation и recovered WAL end, затем вызывает load_temp_timeline. Global map ставит CreationInProgress и проверяет generation tombstones против concurrent resurrection. install_temp_timeline запрещает перезапись существующего corrupt/unloaded directory, sync-ит tenant/workdir, делает durable rename temp в final, затем load/bootstrap timeline. Failure удаляет volatile creation marker и возвращает ошибку; CreationInProgress не считается success. Это конкретная последовательность установки acceptor data+metadata, отдельно от bootstrap PGDATA compute. Donor retention hold прослежен с отдельной ранней cleanup-границей; полный post-install membership protocol остаётся открытым.

[safekeeper/src/bin/safekeeper.rs:482–500](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500), [safekeeper/src/pull_timeline.rs:650–683](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L650-L683), [safekeeper/src/pull_timeline.rs:710–786](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786), [safekeeper/src/timelines_global_map.rs:339–468](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468), [safekeeper/src/timelines_global_map.rs:723–751](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751).

<a id="static-2026-12-22"></a>

## Статическое углубление 2026-12-22

Расширена прежняя граница pageserver: прослежены batch→last_record, durable layer/directory→disk-consistent и отдельное scheduling remote index. Проверен donor WAL-removal hold и compute bootstrap на selected LSN. Это закрывает конкретные пробелы трассировки, но не полный SQL authority/remote failure proof. [Подробности](commit-barrier-analysis.ru.md), [batch][ps-batch], [layers][ps-flush], [donor][hold], [compute][compute].

[Six-question brief](analysis-brief.ru.md) · [Components](project-overview.ru.md) · [Diagrams](architecture-overview.ru.md) · [Commit/recovery chains](commit-barrier-analysis.ru.md) · [Source register](source-verification.ru.md) · [UX](user-experience.ru.md) · [Administration](admin-experience.ru.md) · [PGiraffe takeaways](design-takeaways.ru.md).


## Результат независимой перепроверки

Уточнён cancel: WARNING может завершить wait без quorum, сохранив локальный COMMIT. Прослежены election donor selection → term history → basebackup-LSN guard и ожидание всех online safekeepers в основном bootstrap-sync пути, с ранними выходами, описанными ниже. Normal/recovery stream проверен до term guard при чтении bytes. Retention hold имеет конкретный cleanup gap до создания SnapshotContext. [Подробности](commit-barrier-analysis.ru.md), [guard][basebackup-guard], [cancel][syncrep-exit], [hold][hold-create].

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362


**Remote publication имеет ещё две границы.** Здесь generation — attachment generation tenant shard в storage controller, а не membership generation safekeepers. Upload queue не позволяет index обогнать upload/delete слоя, на который ссылается публикуемый или active index; index uploads сериализованы. Worker повторяет failed upload и после успешного index upload обновляет clean index/projected remote LSN под queue mutex. При generation-aware режиме и включённой обработке LSN updates это ещё не visible LSN: DeletionQueue проверяет generation через controller, который сравнивает её с памятью и сохранённой записью БД. Лишь положительный результат обновляет visible slot; stale/missing generation не публикуется. Safekeeper feedback использует visible LSN. Legacy `generation=None` публикует сразу; отключённая обработка updates не продвигает visible frontier этим путём. Это конкретная защита remote-retention frontier, не fencing SQL compute. [Queue dependencies][remote-deps], [ordering][remote-order], [upload][remote-upload], [retry][remote-retry], [publication][remote-publish], [validation][remote-validate], [controller][remote-controller], [SQL][remote-generation-sql], [feedback][remote-feedback].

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

[remote-generation-sql]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/storage_controller/src/persistence.rs#L840-L869
