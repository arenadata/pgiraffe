# Neon Safekeepers: Архитектурные выводы для PGiraffe

[English](design-takeaways.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## 💡 Хранитель WAL не обязан исполнять SQL

У WAL voter нет heap, поэтому replacement suffix решается как работа с журналом. Для PGiraffe полезно разделить payload acceptance и SQL execution; это не отменяет repair обязательств compute/pageserver. Цена — новая архитектура хранения. [History][elected], [compute][compute].

## 💡 Несколько явных publication frontiers

Quorum → ingest → local disk → remote index — разные зависимости. У PGiraffe каждая должна иметь owner, crash recovery и понятный смысл ACK. `lastApplied` без указания FSM недостаточен. [Quorum][quorum], [ingest][ps-batch], [disk/upload][ps-flush].

## 💡 Удерживать donor history до завершения передачи

Snapshot устанавливает WAL-removal hold под тем же shared lock, где выбирает диапазон; install отдельно валидирует и durably публикует state. Полезный пример lifetime pinning, а не только retention по таймеру. Его надо замыкать на все error/cancel выходы: в этом коде fallible acquisition до создания SnapshotContext ещё не покрыт его Drop. [Hold][hold], [install][install-files].

## ⚠️ SyncRep feedback не равен запрету всех speculative effects

Native commit остаётся отдельной стадией; cancel/settings меняют wait. Temporary/unlogged state локален. Для PGiraffe нужно явно определить SQL contract и допустимые overrides. [PG][pg-commit], [cancel][pg-cancel], [storage][smgr].

## ⚠️ Замена compute требует целого storage/control plane

Избавление от переноса relation pages старого узла достигается разделением хранения, не одним extension. Выгоду UX следует сопоставлять с операционной ценой safekeepers/pageserver/remote store и ядра fork. [Compute][compute], [fork][fork-recovery].

## ❓ Нельзя переносить протокол целиком по аналогии с Raft

Generation/history и term-start похожи на нужные safeguards, но full administrative transition, superseded-compute reads, все remote failure cases и mixed versions остаются отдельными обязательствами. [Реестр](source-verification.ru.md).


## 💡 Проверять совместимость compute с выбранным WAL prefix

Basebackup-LSN guard не разрешает обычному walproposer продолжить несовместимый compute: требуется новая копия. Для PGiraffe полезен явный admission contract между выбранной историей и физической копией; перечисленные исключения должны иметь собственное обоснование. [Guard][basebackup-guard].

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[elected]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259
[fork-recovery]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xlog.c#L5086-L5145
[hold]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L348-L410
[install-files]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-flush]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L5252-L5372
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42

[basebackup-guard]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1335-L1435


**Дополнение:** завершение remote index upload и право продвинуть visible retention horizon разделены generation validation. Для PGiraffe полезно явно отделять наличие сохранённых данных от полномочия объявить их доступными для удаления старой истории. Это storage-generation contract, не универсальная проверка полномочий SQL лидера. [Publication][remote-publish], [validation][remote-validate].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185
