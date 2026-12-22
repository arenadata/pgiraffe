# Neon Safekeepers: Развёртывание и администрирование

[English](admin-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Компоненты и конфигурация

Нужны согласованные PostgreSQL fork/extension, compute tooling, safekeeper service, pageserver, endpoint/proxy/control-plane services и storage/remote upload infrastructure. Точные роли broker/storage controller зависят от режима; нельзя превращать source tree всех этих сервисов в вымышленную единственную команду установки. PG14–17 gitlinks перечислены отдельно; native proof этого досье относится к PG16. [Dependencies][links], [compute][compute], [page layers][ps-flush].

Настроить tenant/timeline IDs, endpoint spec, safekeeper addresses/generation, pageserver и storage credentials, sync policy. `no_sync` исключается из strict durability claim; synchronous settings должны быть effective, не только написанными в первоначальном spec. [Control][control], [generation][membership], [promotion settings][promote].

## Bootstrap и repair

Safekeeper install: donor snapshot hold → temp files → validate → sync → durable directory publication → load. Compute: selected safekeeper LSN → pageserver basebackup → новый PGDATA. Не заменять второе удалением хвоста на уже работавшем compute. [Donor][hold], [pull][pull], [install][install-files], [compute][compute].

## Наблюдаемость, retention, обслуживание

Следить отдельно за local WAL write/flush, commit certificate, pageserver last_record/disk/remote, upload horizon, generation и pending truncate. WAL GC ограничивает минимум persisted horizons; offload обновляет backup_lsn после upload. Отставание страниц или remote store — другая проблема, чем отсутствие quorum. [Horizon][horizon], [offload][backup], [layers][ps-flush].

Совместимость форматов control/WAL, все mode switches, удаление последнего полезного donor и major PG upgrade не получают универсальной безопасной процедуры из наличия membership endpoint. Операционные latency/RTO и независимость сервисов не измерялись. Документация описывает source contracts, не проверенную самостоятельную production-инсталляцию.


## Условия bootstrap и cleanup

Guard walproposer проверяет basebackup LSN против выбранной истории, со специальными исключениями. Sync-safekeepers может ждать все online узлы, что отличается от минимального quorum COMMIT. Resident snapshot hold снимается асинхронно после Drop созданного context; ранняя ошибка guard acquisition до context имеет отдельную cleanup-границу. Не считать любой неуспешный snapshot автоматически освобождённым. [Guard][basebackup-guard], [sync][sync-completion], [hold creation][hold-create], [Drop][hold-lifetime].

[backup]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_backup.rs#L404-L467
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[control]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/remove_wal.rs#L1-L33
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[links]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/.gitmodules#L1-L16
[membership]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/state.rs#L269-L292
[promote]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L87-L105
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[pull]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435

[sync-completion]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L2134-L2174

[hold-lifetime]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L97-L120

[hold-create]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L388-L413


При диагностике различать uploaded/projected remote LSN и validated-visible LSN: задержка controller validation может удерживать feedback и WAL retention после успешной загрузки index. Это не отсутствие WAL quorum. [Publication][remote-publish], [validation][remote-validate], [feedback][remote-feedback].

**Bootstrap sync имеет ранние выходы.** Ожидание persisted commit от всех кажущихся online safekeepers относится к `HandleSafekeeperResponse`, когда sync доходит до этого цикла. `ProcessPropStartPos` завершает sync при пустой истории; `HandleElectedProposer` завершает его при `truncateLsn == propTermStartLsn` без нового all-online раунда. Кроме того, compute до запуска sync может принять fast status-check: quorum ответов должен иметь одинаковые `commit_lsn == flush_lsn`. Этот status-check не читает term/generation из ответа и сам по себе не доказывает joint-configuration transition. [Zero history][sync-fast-zero], [horizon][sync-fast-horizon], [compute check][bootstrap-status], [predicate][bootstrap-status-check].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185

[remote-feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L542-L559

[sync-fast-zero]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1340-L1360

[sync-fast-horizon]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1244-L1270

[bootstrap-status]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1413-L1486

[bootstrap-status-check]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/sync_sk.rs#L54-L98
