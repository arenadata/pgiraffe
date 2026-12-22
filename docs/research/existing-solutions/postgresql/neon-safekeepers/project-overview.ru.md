# Neon Safekeepers: Обзор проекта

[English](project-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**Neon отделяет PostgreSQL compute от согласуемого WAL и от хранения страниц.** Walproposer передаёт physical WAL safekeepers; их Paxos-derived протокол выбирает историю и даёт quorum LSN. Pageserver получает разрешённый поток и хранит версии страниц; в настроенной synchronous ветви native SyncRep связывает ответ SQL COMMIT с quorum feedback. Это не реализация Figure 2 Raft один к одному.

## Компоненты и область

Compute — модифицированный PostgreSQL с preload `neon`, storage manager и walproposer. Safekeepers хранят raw WAL, term/history/generation и горизонты. Pageserver ingest-ит записи, хранит versioned page layers и обслуживает запросы страниц по LSN. Compute tools/control plane подготавливают PGDATA и endpoint lifecycle; proxy маршрутизирует начальное подключение. Object storage и storage management — самостоятельные зависимости. [Compute bootstrap][compute], [storage adapter][smgr], [sender][send], [pages][ps-page], [proxy][proxy].

## Интеграция и версии

Это fork + extension + внешние сервисы: **класс 3 для новых интерфейсов**, с **изменённым core recovery** и отдельной ответственностью класса 4; не stock-PG extension. Fork экспортирует SMGR interface и читает `neon.signal`. При этом term/vote/quorum остаются в walproposer/safekeeper; наличие core recovery/readiness изменений не означает новый consensus wait внутри native XLogFlush. [SMGR API][fork-smgr], [core recovery][fork-recovery].

Главный pin — `fa504217c61bbcaf5c512d75830564541f917f8f`. PG16 gitlink — `a42351fcd41ea01edede1daed65f651e838988fc`; именно этот fork используется для native transaction trace. В main pin также перечислены PG14/15/17 submodules, но их эквивалентность всем выводам здесь не доказана. Оригинальные gitlinks не инициализировались; PG16 прочитан из отдельной закреплённой копии. [Gitlinks][links].

## Объект консенсуса

Согласуются WAL bytes, term boundaries и конфигурация safekeepers, не SQL commands. Нет обязательного отдельного replicated payload-ledger поверх тех же WAL bytes. Safekeeper flush, quorum commit, pageserver ingest, local layer durability и remote consistency — разные координаты. [ACK][append], [quorum][quorum], [pageserver publication][ps-batch].


[append]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385
[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[fork-recovery]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xlog.c#L5086-L5145
[fork-smgr]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/include/storage/smgr.h#L101-L152
[links]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/.gitmodules#L1-L16
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[ps-batch]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2867-L2945
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[quorum]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42
