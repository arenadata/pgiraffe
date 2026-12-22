# Опыт развёртывания и администрирования

[English](admin-experience.md) | Русский

**Назначение.** Восстановить путь администратора dirac/pg-raft: установка → настройка → bootstrap → эксплуатация → обслуживание → восстановление → обновления. Оценивать его относительно [продуктовых принципов PGiraffe, §3](../../../../project-principles.ru.md).

**Короткий ответ.** Dirac объединяет Raft, перехват WAL, управление локальным PostgreSQL и backup в одном `pg_raft_node` на каждом сервере. Администратор готовит PostgreSQL и Dirac, согласует статическую конфигурацию узлов, предоставляет общее файловое хранилище backup, один раз запускает `pg_raft_initdb`, затем узлы и отдельный `pg_raft_proxy`. Первоначальный restore, promotion, возврат в standby и периодические backup автоматизированы; поставка, доступность proxy/store, безопасность интерфейсов, изменение состава и обновления не закрыты единым эксплуатационным механизмом.

**Статус и доказательства.** Разбор кода по 2026-12-22; даты и конфигурации сохранённых проверок не менялись; ревизия [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef), исходный checkout чистый. Ниже явно разделены механизм по коду, наблюдение эксперимента и неподтверждённая процедура. Это описание экспериментального проекта, а не проверенный production-runbook. Полный SQL/клиентский путь — в [user-experience](user-experience.ru.md); механика четырёх режимов — в [commit-barrier-analysis](commit-barrier-analysis.ru.md).

## 1. Что устанавливать и сопровождать

| Компонент / зависимость | Где и когда требуется | Обязанность администратора / подтверждение |
| --- | --- | --- |
| PostgreSQL и его утилиты | На каждом узле; отдельный временный PG при bootstrap | Подготовить `install_dir/<major>/bin`: `postgres`, `initdb`, `pg_basebackup`, средства проверки и `pg_controldata`; Dirac сам запускает PG. [Пути][init], [процессы][pg] |
| `pg_raft_node` | Один daemon на каждый PG; PG создаёт собственные backend/background processes | Raft, capture, локальный replication server, supervisor и backup встроены в daemon; отдельные etcd/Patroni для этого пути не нужны. [Node][node-start] |
| `pg_raft_initdb` | Один запуск на новый кластер | Создать исходную базу и первый backup; это не постоянно работающий сервис. [Bootstrap][init] |
| `pg_raft_proxy` | Отдельный процесс для единой клиентской точки входа | Установить, запускать и наблюдать отдельно; автоматическая HA самого proxy и единый отказоустойчивый адрес поставкой не обеспечены. [Proxy][proxy-start], [документация][proxy-doc] |
| `DirBackupStore` | Один общий каталог **на кластер**, доступный всем узлам | На разных хостах обеспечить shared filesystem, права, место, доступность и корректные rename/fsync/mtime. Это внешнее хранилище, не встроенная репликация каталога и не S3. [Store][store], [backup][backup] |
| FUSE 2 | В режиме `wal_capture="fuse"` | Linux: libfuse 2, доступный `/dev/fuse`, mount/unmount через разрешённый `fusermount`; macOS: macFUSE. PG и mount должны быть доступны одному служебному пользователю. Mount делает сам daemon. [FUSE][fuse] |
| Патч PG + `pg_raft_wal` | В режиме `wal_capture="hook"` | Собрать PG с новыми hooks и модуль; Node задаёт preload и Unix socket. Это класс 3 интеграции, не extension на произвольном штатном PG. [Сборка][hook-build], [настройка][node-config] |
| Инструменты сборки и runtime-библиотеки | При сборке из исходников; shared libraries нужны и при запуске | C++23, Boost.Build, Boost, toml11, cxxopts, OpenSSL; скрипты также собирают LZ4/PG. Текущая сборка линкует libfuse, Linux proxy — liburing, даже при выборе другого capture/relay режима. Restore вызывает `/usr/bin/rsync`. [Build][build], [proxy build][proxy-build], [restore][pg-restore] |

**Поставка и версии.** В checkout есть сборка через `b2` и скрипты зависимостей; пакетная установка, контейнерный deployment и production service manifests в нём не найдены. Наличие поддерживаемых готовых пакетов/образов вне checkout не подтверждено. Корневой upstream README заявляет macOS/clang 17/macFUSE и Linux/gcc 14/libfuse 2, но содержит устаревшие сведения о PG17 и LMDB. Текущие `Config` и скрипты выбирают PG18/18.7, журнал — собственный ledger. Нельзя выводить совместимость со «всеми PostgreSQL» из отсутствия server-core patch в FUSE. Скрипт обычной сборки PG отдельно меняет libpq Makefile. [README][upstream], [config][config], [installer][installer], [ledger][ledger-doc]

`external/install.sh` очищает `/opt/pg_raft/*` и `external/BUILDS`: его нельзя считать безвредным обновлением существующей установки. Root для самого PG не нужен; администратор заранее предоставляет writable install/data/store/socket directories обычному служебному пользователю и права FUSE. Общую systemd/container-конфигурацию, сбор логов и запуск после reboot поставка за него не создаёт. [Installer][installer], [FUSE][fuse]

**Наш исследовательский стенд — отдельный случай.** Использованы Ubuntu/GCC13, cache-local зависимости, исправленные пути и снятый `-Werror` для PCH diagnostic; PG18.7 и модуль собраны отдельно. Изменений реализации Dirac нет. Четыре smoke-режима выполнялись одним patched PG binary, в FUSE hooks не активировались; это не отдельная проверка stock-дистрибутива PG. Подробности и hashes: [сборка и проверки](experiments/commit-barrier/README.ru.md), [evidence-summary](experiments/commit-barrier/evidence-summary.json).

## 2. От пустых машин до первого подключения

1. **На каждом хосте:** установить согласованные PG/Dirac binaries и runtime dependencies; назначить владельцев каталогов и обеспечить доступ к store. Для FUSE проверить устройство и mount permissions; для hooks — точное соответствие patched PG и модуля.
2. **На весь кластер:** подготовить согласованный TOML. `[[server]]` задаёт упорядоченный список; ID — индекс с нуля. Список и соответствие ID должны совпадать у всех узлов и proxy; локальный `dir` может обозначать локальное хранилище. Зарезервировать PG/HA ports, весь диапазон proxy ports и короткий `socket_dir`. Выбрать capture/wait и ledger-sync контракт **до** запуска. [Parser][parser], [config][config]
3. **Один раз, до Node:** выполнить `pg_raft_initdb --config <config.toml> [--port <bootstrap-port>]`. Утилита создаёт scratch PGDATA, запускает `initdb --data-checksums`, применяет PG/HBA настройки, поднимает временный primary, делает `pg_basebackup -X stream`, проверяет backup и публикует его в store; временный PG останавливает. По умолчанию использует PG port первого server. Непустой store отклоняется — отдельный store на кластер. [CLI][init-cli], [реализация][init], [PG init][pg]
4. **На каждом узле, при старте службы:** `pg_raft_node --config <config.toml> --id <N>`. Node открывает локальное Raft-состояние; при отсутствии PGDATA восстанавливает latest backup, подключает capture и локальный sender, запускает PG как standby. Избранный лидер отдельно догоняет PG и выполняет promotion. **Строка `Node … started … as a standby` ещё не означает готовность primary.** [Start][node-start], [promotion][promote]
5. **На proxy-хосте:** `pg_raft_proxy --config <config.toml>`; затем проверить `/primary`, `/status.json` и SQL через главный endpoint. `/primary` должен показать выбранный serving-узел; SQL — `pg_is_in_recovery() = false`. Проверить приложение и replay остальных узлов, а не только открытый TCP port. [CLI][proxy-cli], [HTTP][http]

```text
curl http://<proxy-host>:<http-port>/primary
curl http://<proxy-host>:<http-port>/status.json
psql "host=<proxy-host> port=<proxy-port> dbname=postgres user=<sql-role>" \
  -c 'SELECT pg_is_in_recovery();'
```

Это проверенные формы CLI/API, не готовая конфигурация безопасности. Пароль передаётся штатными средствами libpq, не записывается в такой пример.

**Существующая база.** У `pg_raft_initdb` нет опции принять существующий PGDATA или подключиться к работающему PG: он всегда создаёт новую базу. Поддерживаемая процедура физического import/adoption в этих CLI/code paths не обнаружена. Подмена store чужим backup не является установленным способом миграции. Загрузка SQL в уже созданный кластер — отдельная миграция средствами PG, здесь не проверялась. [Init][init], [CLI][init-cli]

## 3. Конфигурация: что именно должен согласовать оператор

| Настройка | Значение по умолчанию / применение | Эксплуатационное значение |
| --- | --- | --- |
| `dir`, `install_dir`, `pg_major_version` | `dir` пустой; install `/opt/pg_raft/postgresql`, major `18` | Задать явный рабочий каталог; binaries ищутся в `<install>/<major>/bin`. Выбор major не выполняет upgrade |
| `[[server]]`: `hostname`, `pg_port`, `ha_port` | Упорядоченный статический список | `hostname` нужен для соединений; Node слушает HA port на IPv4 wildcard. Нельзя переставлять ID при сохранённом состоянии |
| `socket_dir` | `/tmp` | Короткий локальный путь. Sender выбирает свободное имя `.s.PGSQL.<port>`, начиная с `pg_port+20000`; hooks — `.s.pg_raft.<pg_port>`. Это Unix sockets, не внешние TCP replication ports |
| `proxy_pg_port`, `proxy_http_port` | `5432`, `8080` | Главный SQL port плюс `N` фиксированных ports `base+1+i`; HTTP отдельно. CLI слушает `0.0.0.0` по `ProxyOptions`; параметра listen address в его аргументах/TOML нет |
| `wal_capture`, `commit_wait` | `fuse`, `fsync` | Два независимых выбора; четыре сочетания ниже. Неверные значения parser отклоняет |
| `leader_sync`, `follower_sync` | Оба `false` | ACK обычно не ждёт fdatasync ledger. Оба `true` включают sync на пути кворумного подтверждения; это необходимое условие исследуемого более строгого режима, не доказательство всех power-loss сценариев |
| `pg_config`, `pg_hba` | Применяются `pg_raft_initdb` | В текущем Node нет повторного применения этих TOML секций к существующей базе. `pg_raft.conf` с ролью/capture Node переписывает при старте; остальные PG files требуют отдельного управления |
| PG defaults | `fsync=on`, `synchronous_commit=on`, `wal_sync_method=fdatasync`, `wal_level=replica`, `wal_recycle=off`, `wal_init_zero=off` | Overrides разрешены; отключение/обход ожидаемого flush/commit path может ослабить гарантии. Нельзя переносить поддержку одного sync method на все остальные |
| `backup_store` и три backup thresholds | Store обязателен; `backup_interval_secs=21600`, `backup_wal_size=4294967296`, `backup_pending_timeout_secs=120` | Общий доступ и место; staggered deadlines и refreshed pending leases. Эти параметры не означают автоматическое удаление старых backup |
| `ledger_file_size`, `write_op_bytes`, `io_threads` | `1 GiB`, `64 KiB`, `2` | Дополнительное хранение/I/O и batching; ledger file — степень 2, >32 MiB и ≤2 GiB |
| Таймеры | `Options`: election base `200 ms`; `NodeOptions`: poll `500 ms`, promotion `60 s` на этап, backup check `60 s` | Это defaults C++ API, **не доступные TOML-настройки CLI**. Proxy API: failover window `30 s`, upstream connect `5 s`; CLI дополнительно предоставляет engine/threads/spin-us |

Основания таблицы: [config][config], [parser][parser], [PG defaults/HBA][pg], [generated config][node-config], [Unix sender][sender-socket], [hook listener][hook-socket], [Raft options][raft-options], [Node options][node-options], [Proxy options][proxy-options], [CLI][proxy-cli]. Изменение TOML не является reload: приложения читают его при запуске; handler для reload Dirac не реализован. `PgInstance::reload()`/штатный PG reload — другой механизм. [Node CLI][node-cli], [PG reload][pg-reload]

| Capture + wait | Как primary ждёт Raft | Дополнительная обязанность оператора |
| --- | --- | --- |
| FUSE + `fsync` | Перехваченный WAL fsync ждёт Raft commit | Сохранить путь явного WAL flush через FUSE; в нашем FUSE probe `O_SYNC/O_DSYNC` его не заменяли |
| FUSE + `sync_rep` | fsync ждёт локальный append; штатный PG SyncRep ждёт synthetic `SyncAcker` | Сохранить `synchronous_standby_names='pg_raft'` и подходящий `synchronous_commit`; cancellation native wait может отпустить локальный commit до quorum |
| Hooks + `fsync` | Custom flush hook ждёт Raft commit | Patched PG и preload должны совпадать; это не FUSE mount |
| Hooks + `sync_rep` | Flush завершается локально; custom commit hook ждёт Raft | Commit hook не прерывался cancel в нашем probe, но вызывается лишь при соответствующих условиях PG; `local/off` могут его обходить |

Во всех четырёх вариантах follower PG остаётся штатной physical standby и получает согласованный WAL от **локального** sender Dirac. Межузловая доставка идёт через Raft. `remote_apply` synthetic ACK не подтверждает redo другого PG. Даже в fsync-режиме `synchronous_commit=off` позволяет ранний ответ; смена `synchronous_standby_names` критична для FUSE/sync_rep. Кроме того, `pg_config` parser принимает числа/строки, но не TOML boolean; значения выводятся в PG config как текст, поэтому PG quoting должен быть корректным. Это часть эксплуатационного контракта, а не безопасные произвольные tuning knobs. [Tracker][tracker], [настройки и native callers](commit-barrier-analysis.ru.md), [проверки](experiments/commit-barrier/README.ru.md)

**Границы поддержанного layout.** Основной стек рассчитывает на WAL segment 16 MiB и WAL block 8 KiB. Штатный bootstrap соответствует этому; иная сборка/геометрия не покрывается общим утверждением «PG без патча». Внешние tablespaces требуют отдельного переноса: backup не задаёт `-T`, store и restore сохраняют symlinks, а PGDATA tree не включает произвольные внешние деревья. [Код и условия](source-verification.ru.md#compatibility).

### Доступ, роли и TLS

SQL-роли и пароли — состояние PG, изменяемое через SQL на primary и переносимое с WAL. HBA, сертификаты и конфигурационные файлы не распространяются такими SQL/WAL-изменениями: первоначальные файлы могут попасть в physical backup, но текущие изменения/ротацию нужно обеспечивать на каждом узле. Proxy передаёт SQL/TLS поток PG; для одного клиентского имени сертификат выбранного PG должен подходить этому имени. Наш probe подтвердил SCRAM и `verify-full` до/после handover только на тестовой роли и временном сертификате. [PG config][pg], [user experience](user-experience.ru.md), [TLS-проверка](experiments/user-experience/README.ru.md)

HBA **дописывается** к файлу `initdb`: сначала пользовательские строки, затем defaults проекта, но после уже существовавших правил. Нельзя заявить эффективный SCRAM для всех подключений по одному списку defaults. Встроенные poll/backup/SyncAcker connections используют локальный PG; изменение HBA/паролей должно сохранять их работоспособность. Важное ограничение: встроенный `PgClient` идёт на loopback как `$USER` (fallback `postgres`) и отклоняет запрос пароля; `SyncAcker` использует имя effective OS user и также принимает только `AuthenticationOk`. Перевести все локальные подключения на SCRAM без изменения этих клиентов нельзя. Bootstrap не создаёт отдельные application credentials — SQL-роли нужно подготовить отдельно. Готового механизма распространения credentials или сертификатов у Node не установлено. [HBA][pg], [poll client][poll-auth], [acker][acker-auth], [backup tools][pg-backup]

HTTP — plain read-only GET без аутентификации: `/health`, `/primary`, `/status`, варианты `.json`/`.html`. Raft HA listener также не имеет установленной аутентификации peer identity, TLS в server handshake не реализован. Локальный WAL sender отвечает `AuthenticationOk`; hook socket принимает запросы без отдельной проверки credentials в данном пути. Их граница доступа — размещение сети, права socket directory и umask, обеспеченные оператором. CLI не предоставляет отдельной настройки HTTP bind/auth; `proxy_http_port=0` означает OS-assigned port, **не отключение HTTP**. [HTTP][http], [bind][proxy-start], [Raft handshake][handshake], [local sender][sender-auth], [hook listener][hook-socket]

## 4. Что видно оператору

- **Proxy жив:** `/health` всегда отвечает `200 ok` после обработки GET; это не проверка PG, лидера или кворума. **Маршрут выбран:** `/primary` — `200` с server/hostname/port либо `503`; tracker выбирает единственный узел с HA-признаками leader+serving. Это наблюдение proxy, не новый quorum round. При promotion неудачный `CHECKPOINT` лишь пишет warning и сам по себе не блокирует `serving=true` — serving не подтверждает успех всех подготовительных шагов. [Promotion][promote] [HTTP][http], [tracker proxy][leader-tracker]
- **Состояние узлов:** `/status.json` показывает connected/leader/serving, `applied_idx`, `primary_flushed_lsn`, `standby_applied_lsn`, ошибки и bridge counts. `applied_idx` — Raft apply/materialization, не PG redo. Отдельные log head, commit index, match index каждого voter и доказательство текущего кворума этим API не выдаются. Ответы собираются поочерёдно с ожиданием до 2 s на node, не являются атомарным snapshot кластера. [Status][status], [wire status][status-wire], [timeout][status-timeout]
- **PG действительно готов:** SQL `pg_is_in_recovery()`, на standby — `pg_stat_wal_receiver` (`written_lsn`, `flushed_lsn`) и `pg_last_wal_replay_lsn()`; на primary — `pg_current_wal_flush_lsn()`. Это отдельные координаты PG; их нельзя сравнивать численно с Raft index. Node проверяет также принадлежность `postmaster.pid` своему PG. [PG poll][poll], [readiness][pg-ready], [PG18 monitoring][pg-monitor]
- **Логи:** logger и перенаправленные PG stdout/stderr идут в stderr daemon; оператор организует сохранение, rotation и alerts. Полезные признаки: `serving as the primary`, `PostgreSQL restarted as a standby`, `stored the backup`, `restore failed`, `Stepdown … calling it off`. Ни принятие сигнала, ни `Node … started` не заменяют проверку итогового serving/SQL/replay. [Logger][logger], [process pipes][process], [promotion][promote], [restart][rejoin]

Для blocked COMMIT разделять потерю кворума, storage latency/error, ожидание flush/hook и отсутствие synthetic standby; смотреть PG wait events, GUC и node logs вместе. При lag — раздельно Raft materialization и PG replay. При нехватке места проверять PGDATA, рабочий WAL, ledger, materialized WAL, scratch и backup store: штатной общей панели ёмкости/lag/quorum и автоматического устранения ENOSPC не установлено. Некоторые ошибки `latest()/pending()/begin()` в backup loop лишь прекращают очередную попытку: отсутствие строки `backup failed` не доказывает свежесть backup. [Backup loop][backup], [error handling][system-error]

## 5. Эксплуатационные сценарии

| Задача | Ручные действия | Автоматически | Проверка результата | Ограничения / основание |
| --- | --- | --- | --- | --- |
| Запуск / рестарт Node | Запустить CLI с прежним ID/config; проверить отсутствие второго экземпляра | Открыть state; убрать stale mount; при необходимости restore/rebuild; старт PG standby и election | Node/PG PID, status, SQL, replay; для лидера serving | Bind port защищает от дубликата локально, не от двух машин с одним ID. [Start][node-start] |
| Остановить Node | `SIGTERM`/`SIGINT` **daemon**, предварительно проверить запас участников | PG fast stop, затем Raft handover/close, sender stop и detach capture | Завершение daemon **и** PG, освобождение mount/socket; новый serving primary при необходимости | Shutdown checkpoint ещё требует quorum; через 12 s ожидания код закрывает Raft, освобождая waits. Это не фиксированный общий stop timeout. [CLI][node-cli], [shutdown][shutdown] |
| Планово сменить лидера | Доступный штатный путь оператора — остановка его Node; отдельной CLI/API switchover с target нет | При shutdown Raft пытается передать роль; новый Node догоняет PG, promote и commit timeline | Новый `/primary`, recovery=false, serving; бывший узел после возврата — standby | Прямой `RaftServer::stepdown()` доступен C++ caller/fixture, не HTTP. Без преемника handover может не состояться. [Handover][raft-stop], [API][stepdown] |
| Отказ PostgreSQL | Наблюдать supervisor и причины падения; не запускать второй PG вручную | Poller обнаруживает exit: primary fence+stepdown, follower restart; неудачи повторяются | PG жив, подходящая роль, replay растёт; не только живой daemon | `restart_after_crash=off` предотвращает самостоятельный PG crash restart. [Poll][poll], [retry][backup], [config][node-config] |
| Отказ / pause daemon | Внешний service manager и отдельная проверка судьбы PG | Callback потери лидерства fencing+kill срабатывает только когда выполняется код daemon | Нет обслуживающего старого primary, новая роль и routing подтверждены | SIGKILL/pause daemon не равен callback; fork path не устанавливает parent-death kill PG. Полное fencing такого отказа не доказано. [Fence][fence], [spawn][process] |
| Отказ proxy | Перезапустить proxy или обеспечить внешний HA endpoint | После старта tracker вновь ищет serving leader | HTTP, новый SQL connect, приложение reconnect | Старые bridges/сессии не сохраняются; Node/Raft не перезапускаются из-за отказа proxy. Собственного proxy HA нет. [Proxy][proxy-start], [документация][proxy-doc] |
| Менять PG настройки | Управлять реальными файлами/GUC всех узлов; согласовать допустимый PG reload/restart | Node переписывает только свой `pg_raft.conf` на start | `SHOW`, HBA/TLS connection test, работа poll/backup/capture | Изменение TOML не доставляет PG config; ручной `pg_ctl promote`/restart обходит role state machine. [Config][node-config], [init][init] |
| Backup / место | Следить за latest backup, leases, свободным местом и доступностью store | Standby создаёт, проверяет и публикует backup; retention обновляет WAL floor | Успешная публикация, доступность файлов, end LSN, пробный restore | Одной свежей записи имени недостаточно для доказательства пригодности восстановления. [Backup][backup], [store][store] |

**Неуспешный stepdown.** В обычном работающем Raft `stepdown()` отменяется после 32 базовых election timeouts, если никто не принял лидерство; узел может остаться лидером. В shutdown другой путь: ограниченное ожидание handover, затем close. Поэтому запрос на передачу роли не является гарантией её передачи, а остановка Node не гарантирует доступность оставшегося состава. [Timeout][stepdown-timeout], [shutdown Raft][raft-stop]

## 6. Состав и замена узла — разные операции

`servers` фиксирует участников, а кворум равен `floor(N/2)+1`; joint consensus / learner admission / online add-remove в исследованных config/protocol paths не обнаружены. `needs_backup` запрещает узлу начинать выборы, **но не превращает его в неголосующего learner**: он продолжает voting/replication. [Quorum][quorum], [наблюдение](experiments/lifecycle/README.ru.md)

- **Вернуть прежний ID с сохранённым диском:** обычный restart, catch-up либо restore при недостаточной истории; состав не меняется.
- **Восстановить стёртый прежний ID:** backup + Raft catch-up поддержаны и проверены для трёхузлового fixture. Старый экземпляр должен быть остановлен/изолирован; доказанного протокола исключения дубликата ID нет.
- **Заменить машину прежнего ID:** перенос ответственности за идентичность, адрес и state на операторе. Совместимость смены IP/DNS, routing caches proxy и процедуры замены отдельно не тестировалась; успешно восстановленный wiped member не доказывает весь сценарий переезда.
- **Остановить / удалить каталог / исключить voter:** это разные действия. Остановка и wipe не уменьшают `N`; добавление `[[server]]`, удаление или перестановка строк меняют трактовку ID/кворума. Безопасный rolling restart после такого редактирования не установлен; не предлагать его как membership-runbook.

## 7. Постоянное состояние, backup и восстановление

| Место относительно `dir/node<N>` | Что хранит / почему требуется |
| --- | --- |
| `data/` | PGDATA: страницы, transaction status, control/config files; не выводится из произвольного оставшегося хвоста WAL |
| `pg/pg_wal/` | Рабочий WAL PG; на primary возможен speculative хвост. `data/pg_wal` — FUSE mount или hooks symlink на этот каталог |
| `raft/ledger/` | Raft entries с собственной копией WAL payload; принятый префикс **и** неподтверждённый хвост; файлы preallocation/install тоже имеют lifecycle |
| `raft/term` | Сохранённые current term / vote; сброс файла не является обычным restart |
| `raft/meta` | Сохранённый checkpoint/apply state, compaction/install boundary; должен соответствовать ledger и materialized WAL |
| `raft/wal/` | Materialized согласованные WAL segments/history; также получает недостающие файлы из backup при restore. Используется sender/rebuild; не произвольно удаляемый cache |
| `running`, `backup/`, `restore/`; внешний store | Marker нечистого завершения; временные копии требуют места; store содержит полные backup и pending leases. Scratch не заменяет завершённый backup |

Основания: [Node paths/start][node-start], [state files][state-files], [ledger format][ledger-doc], [checkpoint][checkpoint], [restore][restore]. Ledger и materialized WAL — отдельные представления: наличие копии байтов не означает, что весь старый PGDATA можно восстановить без нужного backup и истории.

**Backup-механика.** Initial backup делает временный primary; следующие — работающая standby, не primary. По staggered deadlines Node запускает `pg_basebackup -X stream`, проверяет system identifier и `pg_verifybackup` (для shut-down образа — `pg_checksums`), извлекает End-LSN; store копирует дерево во временное имя, синхронизирует и публикует rename с fsync каталога. Lease обновляется до завершения backup/verify; shared mtime/часы влияют на исключение дублирующих попыток. Для loopback backup нужны доступ/HBA и PG walsender, в том числе в режимах без primary SyncAcker; standby должна разрешать hot standby/backup (`hot_standby=on`, `max_wal_senders>0`), а primary — `full_page_writes=on`. [Требования][backup-requirements] [Production][backup], [tools][pg-backup], [publication][store], [policy][backup-policy]

**Retention — не один параметр.** Latest backup задаёт WAL keep-from; compaction дополнительно ограничена checkpoint/applied state, удаление WAL — local PG redo floor. Если backup не продвигается, удерживаемая история может расти. Автоматического удаления старых полных backup в Node не найдено: `DirBackupStore::remove()` — API без операционной CLI/политики. Старый backup без сохранённого после него WAL не обеспечивает произвольное PITR. [Retention][retention], [compaction][compact], [GC][gc], [remove API][store-read]

| Сбой / задача восстановления | Реализованный механизм | Что не следует считать доказанным |
| --- | --- | --- |
| PGDATA отсутствует / непригоден | Restore latest, local WAL setup, replay/catch-up; предусмотрен fallback после failed PG startup | Любой повреждённый PGDATA распознаётся до serving; все страницы автоматически исправляются. [Start][node-start], [restore][restore] |
| Полностью стёрт прежний Node | В том же фиксированном составе получает Raft history/InstallSnapshot и физический backup | Добавление нового voter или безопасное произвольное стирание/клонирование term/ID. Проверен только isolated wiped-member case. [Lifecycle](experiments/lifecycle/README.ru.md) |
| Потеря ledger, term или meta по отдельности | Есть чтение state/checksums и восстановление через протокол; универсальная процедура частичной потери этих файлов не установлена | Удалить один файл и доверять оставшемуся PGDATA. Отсутствующий state file может читаться как начальное значение — это не доказательство корректного repair. [Startup][state-start], [state read][state-read] |
| Потеря `raft/wal` | Возможны materialization из доступных entries и внесение backup WAL | Восстановление только удалённого WAL при сохранённом meta/после compaction. Существующий rematerialization test удалял **WAL и meta**, сохранял ledger. [Test][rematerialize], [checkpoint][checkpoint] |
| Store недоступен / latest повреждён | Зависимые restore завершаются ошибкой/повторяются; backup/retention не получают новый keep-from при failed listing | Автоматический выбор старого пригодного backup или бессрочная работа без store: startup, циклы и ошибки различаются. `get()` копирует файлы; в restore path нет повторного `verify_backup`/system-ID comparison с живым PG. [Read][store-read], [restore][restore], [loop][backup] |
| Бывший primary имеет отвергнутый хвост | Callback fence+kill; managed restart перестраивает рабочий WAL из `raft/wal`; при предусмотренных условиях полный restore | Rebuild WAL = undo страниц PGDATA. Безусловного `pg_rewind`/полного restore на каждый divergent tail нет; особенно `sync_rep` требует проверки speculative pages. [Rejoin][rejoin], [подробности](commit-barrier-analysis.ru.md) |

**Окна отказов.** Restore удаляет содержимое прежнего PGDATA и использует in-place `rsync -a`, без atomic directory switch и отдельного финального fsync всего PGDATA в этом пути. Creation-time backup verification не доказывает отсутствие последующей порчи store. Полный Figure 8, сбой посреди restore/install/compaction, ENOSPC и питание ещё не проверены. Установленные возможности не дают численных RPO/RTO и не доказывают сохранность при произвольной потере питания. [Restore][pg-restore], [план](experiments.ru.md)

**Уточнение статической перепроверки.** Ledger install и физический restore имеют разные этапы восстановления. Проверка backup при создании не повторяется в `DirBackupStore::get`; проверка численного покрытия WAL не удостоверяет system ID/timeline ancestry. In-place copy не имеет единого atomic PGDATA switch. [Порядок, предпосылки и ограничения](source-verification.ru.md#recovery).

## 8. Обновления и откат

- **Dirac:** контролируемое shutdown/restart есть; release-to-release migration, rolling upgrade, rollback и mixed-version совместимость не установлены. Документация перехода LMDB → ledger прямо говорит о создании fresh clusters; текущий формат не читает прежний `raft/` как продолжение. Ledger имеет version field; есть отдельный тест чтения старого `RaftState`, но это не универсальный контракт совместимости. [Migration note][ledger-doc], [format][ledger-format], [state test][state-test]
- **PostgreSQL minor:** Node выбирает executable path, но отдельной процедуры замены PG binary с проверкой совместимости Dirac, backup и capture нет. Поддержку безопасного rolling minor update не выводим из обычных правил PostgreSQL.
- **PostgreSQL major:** комментарий `pg_major_version` обещает upgrade, однако в просмотренных startup/process paths нет запуска `pg_upgrade` или переноса data format; параметр только выбирает binaries и версию ответа локального sender. Изменить `18` на другой major — не выполнить миграцию. [Config][config], [path][init], [start][node-start]
- **Hooks:** поставлен version-specific patch для PG18.7; build script требует соответствующий patch file. Новый PG требует port/review патча и пересборку модуля, а не только замены libpq/расширения. [Build][hook-build]
- **Network/storage compatibility:** framing, сериализация и versioned ledger существуют; переговоров о mixed-version feature set и матрицы rolling/rollback совместимости не найдено. Поэтому смешанные версии и возврат старого binary к изменённому state остаются отдельной исследовательской задачей. [Wire][wire], [ledger][ledger-format]

## 9. Вывод для PGiraffe и границы результата

**Полезная автоматизация:** единый Node владеет PG role transitions, capture и локальным sender; восстанавливает пустого прежнего участника; создаёт standby backup и связывает retention с историей. Администратору не приходится вручную управлять каждой внутренней библиотекой как отдельным сервисом.

**Дополнительные обязанности относительно одиночного PG:** согласовать ID/кворум/адреса, предоставить shared backup store и место для нескольких WAL-представлений, сопровождать proxy endpoint, mount либо patched PG, сохранять условия quorum wait, проверять возврат старого primary и готовность всего кластера. Сложность определяется этими контрактами, а не просто числом процессов.

**Что стоит скрыть внутри PGiraffe:** согласованную поставку PG/module/daemon, проверку опасных GUC и effective HBA, защищённые служебные endpoints, устойчивую идентичность и membership workflow, полный progress/backup/space monitoring, проверяемый recovery и upgrade/rollback. Полезен единый операторский результат операции: «передача роли завершена», а не только «команда принята».

**Экспериментально подтверждено ранее:** PG18.7 smoke всех четырёх режимов; отдельный standby backup и восстановление стёртого прежнего участника; managed handover с libpq; targeted hook/FUSE tests. [Barrier evidence](experiments/commit-barrier/README.ru.md), [lifecycle](experiments/lifecycle/README.ru.md), [UX/TLS](experiments/user-experience/README.ru.md). Backup/recovery upstream cases использовали defaults ledger sync=false; handover/UX — hooks/fsync с обоими sync=true. Это разные области доказательства. В текущем разборе новых fault experiments не запускали.

**Открыто:** production distribution/support matrix, daemon-death fencing, полный PGDATA repair/Figure 8, corrupted/latest backup и store outage, interrupted restore/install и power loss, partial-state loss, безопасная замена машины/ID, обновления и rollback. CLI/HTTP/формы конфигурации проверены по исходникам; данный документ не утверждает их runtime-проверку во всех режимах.

[init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L12-L109
[pg]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L70-L126
[node-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L174-L382
[init-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_initdb.cc#L1-L48
[proxy-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L217-L271
[proxy-doc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L25-L33
[store]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L129-L155
[backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L945-L1041
[fuse]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse.cc#L23-L121
[hook-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[node-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/Jamroot.jam#L4-L60
[proxy-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L10-L25
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[upstream]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L12-L110
[config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L10-L104
[installer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/install.sh#L1-L43
[ledger-doc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md#L29-L44
[parser]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.cc#L9-L133
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[proxy-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/pg_raft_proxy.cc#L12-L62
[http]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L162-L217
[sender-socket]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.cc#L25-L66
[hook-socket]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L141-L168
[raft-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/options.h#L5-L52
[node-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.h#L32-L39
[proxy-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L19-L36
[node-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_node.cc#L12-L49
[pg-reload]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L248-L252
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L853-L942
[pg-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L431
[handshake]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/net/server.cc#L43-L95
[sender-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender.cc#L265-L295
[leader-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L389-L446
[status-wire]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_client_connection.cc#L5-L46
[status-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server_connection.cc#L18-L26
[pg-ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338
[logger]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/logger.cc#L61-L110
[process]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L94
[rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L849
[system-error]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1568
[shutdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L1045-L1111
[raft-stop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1531-L1549
[stepdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1293-L1308
[fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[stepdown-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1509-L1528
[quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L41
[state-files]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L17-L28
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[backup-policy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L57-L99
[retention]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L570-L588
[compact]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[gc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1436-L1506
[store-read]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L204-L249
[state-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L77
[state-read]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1898-L1949
[rematerialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L24-L50
[ledger-format]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.h#L7-L60
[state-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger_test.cc#L457-L487
[wire]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/net/connection.h#L7-L35
[pg-monitor]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/monitoring.sgml#L1726-L1745
[poll-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/status/pg_client.cc#L119-L160
[acker-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L133-L184
[backup-requirements]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/backup.md#L159-L164
