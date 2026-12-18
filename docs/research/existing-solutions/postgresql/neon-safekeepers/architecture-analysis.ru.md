# neondatabase/neon: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `fa504217c61bbcaf5c512d75830564541f917f8f`. Прицельный source review; полный lifecycle-аудит не завершён.

## Область и состояние

Paxos-производный WAL acceptor/proposer протокол, не vanilla Raft. Compute исполняет SQL PG; walproposer передаёт physical WAL safekeeper; pageserver материализует committed history. Устойчивый control file хранит term/generation/history и horizons отдельно от WAL. no_sync выключает durability и исключается из гарантии durable quorum. Точная зависимость PostgreSQL16 — gitlink a42351fcd41ea01edede1daed65f651e838988fc; ранее загружены отдельные файлы, не полный PG build.

Исходники: [safekeeper/src/control_file.rs:195–230](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

## Голос, ancestry и restart

Vote flush-ит полученный WAL, сохраняет больший term до reply и возвращает term history с durable end. Elected проверяет общую history и запрещает truncation ниже committed LSN; physical truncate выполняется до принятия/сохранения history proposer. PhysicalStorage::new сканирует valid end-of-WAL от persisted commit boundary, выставляет flush по найденному концу при условии startup directory fsync и начинает с pending truncation. truncate_wal сбрасывает volatile cursors, ставит pending, удаляет поздние segments, обнуляет suffix, sync-ит файл, затем снимает pending. При ошибке writes запрещены; startup вновь ставит pending, Elected очищает его перед Append. Прерванная truncation повторяется, dirty suffix не считается чистой целью append. Это защищает WAL storage, не heap compute после replay отвергнутого suffix.

Исходники: [safekeeper/src/safekeeper.rs:1052–1088](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [safekeeper/src/safekeeper.rs:1134–1259](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259), [safekeeper/src/wal_storage.rs:165–224](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224), [safekeeper/src/wal_storage.rs:526–598](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598).

## Append, commitment и materialization

Append проверяет generation/term/последовательную позицию до записи; flush-required reply следует после storage flush. Пакетный no-flush ingestion отличается от durable feedback. update_commit_lsn берёт max известного сертификата, затем min(local flush); пересечение cached term_start принудительно flush-ит control, иначе persisted commit может отставать до периодического сохранения. Restart восстанавливает accepted WAL за старым сертификатом и узнаёт commitment снова. Proposer quorum игнорирует feedback ниже начала текущего term; joint generation считает оба quorum и берёт минимум. Обычный WAL sender ограничен commit_lsn; recovery serving может выдавать flush_lsn для repair протокола. Это разные consumers.

Исходники: [safekeeper/src/safekeeper.rs:1262–1385](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385), [pgxn/neon/walproposer.c:1988–2035](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035), [safekeeper/src/send_wal.rs:707–735](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## Видимость PG, чтения, состав и клиенты

walprop_pg_process_safekeeper_feedback преобразует quorum commitLsn в write/flush; pageserver disk_consistent_lsn — в apply. ProcessStandbyReply освобождает native SyncRep waiters, promote задаёт walproposer как synchronous standby. Обычный синхронный commit PG16 ждёт до ProcArrayEndTransaction. Это не SQL ReadIndex запроса и не proof для отменённых/выключенных ожиданий и старых snapshots. Compute replacement/basebackup, ingest/publication pageserver, удаление retention, административные generation transitions и host-pause fencing здесь полностью не прослежены. Граница этого proof не доказывает отсутствия функций в production Neon. Потерянный reply и identity SQL retry — отдельные клиентские обязательства.

Исходники: [pgxn/neon/walproposer_pg.c:2159–2203](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [compute_tools/src/compute_promote.rs:90–105](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| Control; safekeeper | Durable rename кроме no_sync | Term/history/generation; stable | Control load; не SQL snapshot |
| WAL segments; storage | Flush ACK после sync | Sequential append; truncate выбранного suffix | find_end_of_wal; pending truncate |
| inmem commit_lsn; timeline | Periodic/control term-crossing flush | Монотонен в процессе | Restart возможен со старым persisted certificate |
| Материализация pageserver | Отдельное downstream хранилище | Safekeeper send cap установлен; pageserver publication не прослежена | Полный pageserver snapshot/bootstrap/recovery не прослежен |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Stable term → control file |durable rename кроме no_sync; установлено |
| Accepted WAL → flush ACK |установлено для normal path |
| Crash during truncate → pending flag |clean до writes; установлено |
| Commit certificate → pageserver |serving cap установлен; полный ingest/publication не исследован |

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
| Q15 | Bootstrap basebackup/pageserver не завершён |
| Q16 | Связь с native SyncRep установлена |
| Q17 | SQL snapshot authority не установлена |
| Q18 | Proof pageserver/publication неполон |
| Q19 | Read-lock/conflict анализ неполон |
| Q20 | Выбор term history и threshold текущего term |

## Проверки и незавершённое

Rust safekeeper/walproposer build, PostgreSQL compute cluster и power-loss tests не запускались. Runtime validation требует pinned Rust workspace и соответствующую patched PG dependency; ранее загружены selected PG16 files, не полный build. Rust/Cargo отсутствовали в PATH; isolated toolchain не установлен. Source normal/error/restart traces не заменяют pageserver/compute publication и membership fault tests.

[Краткое досье и ранее проверенные источники](README.ru.md).

Сопоставление со штатным PG: [эксперимент native SyncRep PG17.6](../experiments/native-syncrep-boundaries.ru.md) различает ProcArray wait, standby replay, cancellation и restart. Это отдельный эксперимент координатора на stock PG, не тест данной интеграции и не её версии PG.

## Bootstrap acceptor закрывает условие startup sync

Условие startup sync прослежено до start_safekeeper: кроме no_sync он открывает workdir и вызывает utils::crashsafe::syncfs до bind WAL service. Pull bootstrap пишет snapshot archive donor во временный timeline, разрешает только regular files, sync-ит каждый файл и temporary directory, проверяет control-file version/generation и recovered WAL end, затем вызывает load_temp_timeline. Global map ставит CreationInProgress и проверяет generation tombstones против concurrent resurrection. install_temp_timeline запрещает перезапись существующего corrupt/unloaded directory, sync-ит tenant/workdir, делает durable rename temp в final, затем load/bootstrap timeline. Failure удаляет volatile creation marker и возвращает ошибку; CreationInProgress не считается success. Это конкретная последовательность установки acceptor data+metadata, отдельно от bootstrap PGDATA compute. Donor-retention pinning и полный post-install membership protocol ещё не закрыты.

[safekeeper/src/bin/safekeeper.rs:482–500](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500), [safekeeper/src/pull_timeline.rs:650–683](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L650-L683), [safekeeper/src/pull_timeline.rs:710–786](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786), [safekeeper/src/timelines_global_map.rs:339–468](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468), [safekeeper/src/timelines_global_map.rs:723–751](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751).
