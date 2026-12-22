# Neon Safekeepers: Пользовательский опыт

[English](user-experience.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## Путь приложения

Обычный PG driver подключается к endpoint/proxy, который подготавливает соединение с compute и поддерживает cancellation mapping. Это не обещание переноса живого backend после смены compute. Начальный connect retry и повтор SQL после потерянного ответа — разные задачи. [Proxy session][proxy], [relay interface][proxy-module].

## Что означает успешный COMMIT

При effective `synchronous_commit`/standby settings ordinary COMMIT ждёт quorum feedback. `local/off` меняют контракт. Query cancel может снять SyncRep wait с WARNING и сохранить обычное завершение локального COMMIT без установленного quorum; terminate отдельно подавляет дальнейший вывод. Конкретный результат драйвера не испытывался. [Exit branches][syncrep-exit], [completion][commit-completion]. Pageserver apply feedback относится к disk consistency собственного storage, не ко всем SQL-читателям. [PG path][pg-commit], [feedback][feedback], [cancel][pg-cancel].

## Чтения и состояние сессии

Local PG snapshot и pageserver page-version request — разные уровни. Наличие WAL quorum не гарантирует per-request authority для любого old compute. В рассматриваемой цепочке нет универсального SQL request-ID/result storage; ошибки соединения не доказывают rollback и слепой retry может дублировать работу. External control-plane fencing и полный SQL-read контракт требуют дополнительных оснований. [Page service][ps-page], [proxy][proxy].

Session SET/temp objects/locks/cursors/prepared statements не переходят в новую PG-сессию посредством WAL protocol. Temporary/unlogged relations хранятся локально и не получают гарантию переноса persistent page layers. Никакие драйверы и runtime failover здесь не запускались. [Storage][smgr], [compute replacement][compute].

## Оценка для PGiraffe

Полезно скрывать storage consensus за обычным PG endpoint и воспроизводимо создавать compute из выбранной истории. Цена — зависимость от полноценного control plane, страниц по сети, object store и неавтоматизированного в этом разборе endpoint/fencing lifecycle. Малое число действий SaaS-пользователя не означает малое число компонентов самостоятельной установки.


[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[pg-cancel]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L334
[pg-commit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1455-L1518
[proxy]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L95-L146
[proxy-module]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/proxy/src/proxy/mod.rs#L20-L35
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[smgr]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/pagestore_smgr.c#L1-L42

[commit-completion]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/tcop/postgres.c#L1290-L1346

[syncrep-exit]: https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/syncrep.c#L294-L362
