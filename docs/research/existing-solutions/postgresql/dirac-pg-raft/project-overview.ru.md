# dirac/pg-raft: что это за проект

[English](project-overview.md) | Русский

[Архитектура в картинках: отдельно FUSE и WAL hooks](architecture-overview.ru.md).

[Статическая перепроверка: PG write paths, Figure 8, recovery и границы гарантий](source-verification.ru.md).

**dirac/pg-raft — это внешняя HA-система для PostgreSQL, которая пропускает физический WAL через собственную реализацию Raft.** Её цель — связать репликацию журнала, выбор нового primary и продолжение истории после отказа.

Основная реализация написана на **C++**. PostgreSQL продолжает исполнять SQL, управлять страницами и выполнять recovery. Raft согласует **порождённые PostgreSQL байты и операции WAL**.

Публичный экспериментальный проект, лицензия [MIT](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/LICENSE). Описание относится к закреплённой ревизии ниже.

## Ответы на вопросы №1 и №5 — кратко

**№1 — связь журналов:** внешний Raft ledger хранит собственную копию WAL-операций; после commit демон материализует их и ограничивает выдачу локальной standby. На primary он удерживает WAL flush либо отдельное ожидание COMMIT, в зависимости от режима; это не откладывает само исполнение SQL. [Механизм и границы](commit-barrier-analysis.ru.md#question-1).

**№5 — репликация:** между машинами данные переносит собственный Raft, но в локальную standby они поступают по штатному PG-протоколу физической репликации через C++-сервер Dirac и native walreceiver. В FUSE + `sync_rep` дополнительно используется штатный PG walsender/SyncRep с `SyncAcker`; hooks + `sync_rep` заменяет это ожидание запросом к демону. [Четыре участка, подтверждения и режимы](commit-barrier-analysis.ru.md#replication-mechanism).

## Основные программы

| Компонент | Назначение |
|---|---|
| **`pg_raft_node`** | Запускается рядом с каждым PostgreSQL. Перехватывает WAL, участвует в Raft, хранит журнал, управляет локальным PG: запуск, остановка, promotion, backup/restore. |
| **`pg_raft_proxy`** | Отдельный TCP-прокси: на основном порту направляет клиентские подключения к текущему primary. |
| **`pg_raft_initdb`** | Запускает временный PostgreSQL, создаёт и проверяет первый backup кластера. Узлы восстанавливают из него свои исходные PGDATA. |

Большинство внутренних компонентов — Raft, перехват WAL, backup и локальный replication server — входят в `pg_raft_node`.

При смене primary прокси закрывает соединения **основного порта**, направленные к прежнему primary; клиент должен переподключиться. Новое подключение без готового primary удерживается до `failover_window` (по умолчанию 30 с), но существующая SQL-сессия не переносится. Отдельные node ports остаются привязаны к выбранному узлу. [Подробности и libpq-проверка](architecture-analysis.ru.md#client-failover).

Прокси пересылает байты PG-протокола: дедупликация повторных SQL-запросов и привязанный к каждому чтению Raft ReadIndex в проверенном пути не реализованы. При потере ответа на `COMMIT` клиент может не знать исход транзакции.

## Способ интеграции с ядром PostgreSQL

Используется [общая классификация способов интеграции](../integration-classification.ru.md): FUSE — **класс 1**, WAL hooks — **класс 3**.

У проекта два альтернативных режима. Классификация относится к конкретному режиму; наличие загружаемого модуля само по себе не означает работу со штатным непатченым PostgreSQL.

| Режим | Класс интеграции | Изменения исходников PG | Модуль внутри PG | Где реализован Raft |
|---|---|---|---|---|
| **FUSE** — по умолчанию | Внешняя интеграция без патчей PG | Не требуются | Не требуется | Внешний C++-демон `pg_raft_node` |
| **WAL hooks** | Патч ядра для подключения модуля | Требуются: новые hooks и их вызовы в WAL/SyncRep | C-модуль `pg_raft_wal` через `shared_preload_libraries` | Тот же внешний `pg_raft_node`; модуль передаёт события и ждёт ответы |

**FUSE не меняет код PG, но вмешивается в критический путь WAL I/O:** пользовательская файловая система над `pg_wal` перехватывает обычные `write/fsync` PostgreSQL. Отсутствие патча не означает совместимость с любой версией, сборкой, ОС или настройками PostgreSQL.

[Как работают FUSE mount, два пути `pg_wal` и ожидание `fsync`](architecture-overview.ru.md#как-работает-fuse-mount-и-перехват-wal).

**Hooks здесь не относятся к интеграции только через штатные расширения.** Патч добавляет `wal_write_hook`, `wal_flush_hook`, `wal_timeline_hook` и `sync_rep_wait_hook`. Он позволяет обработчику заменить локальный WAL fsync и штатное ожидание SyncRep; это изменение поведения критических путей, а не только уведомления. C-модуль передаёт события внешнему демону через Unix socket. Выборы, Raft log replication и вычисление Raft commit остаются снаружи.

**Перехват и ожидание кворума — отдельные настройки.** `wal_capture=fuse|hook` выбирает способ получения WAL. `commit_wait=fsync|sync_rep` выбирает место ожидания Raft commit: WAL flush либо путь синхронной репликации PG. Значения по умолчанию — `fuse` и `fsync`. В режиме `sync_rep` FUSE использует синтетическую синхронную standby (`SyncAcker`), а hooks — добавленный патчем `sync_rep_wait_hook`. [Все четыре режима: роли PG, использование native walsender и механика синтетической standby](commit-barrier-analysis.ru.md#four-modes).

## Контур консенсуса

`RaftServer` выполняет выборы с проверкой свежести `(lastLogTerm, lastLogIndex)`, использует PreVote и реплицирует ledger через AppendEntries. Новый лидер добавляет пустую запись своего term. Продвижение commit по большинству требует записи текущего term; предшествующий префикс фиксируется вместе с ней. Это механизмы собственной реализации, а не вызов внешнего etcd или другой Raft-службы.

Состав и кворум берутся из `config.servers`: большинство — `floor(N/2)+1`. В проверенных путях онлайн-смена состава через joint consensus не найдена. Восстановление данных узла не следует трактовать как реализованный протокол изменения голосующего состава.

<a id="local-standby-source"></a>

## Путь данных: локальная standby получает WAL от своего демона

**Роли PostgreSQL primary и standby существуют, но основной поток WAL не идёт напрямую от PG primary одной машины к PG standby другой. Каждая локальная PG standby подключается к своему `pg_raft_node`, который выступает для неё сервером протокола физической репликации.**

```mermaid
flowchart LR
    subgraph A["Узел A — текущий primary"]
        direction TB
        PGA["PostgreSQL primary<br/>исполняет SQL, создаёт WAL"]
        subgraph DA["pg_raft_node A"]
            CA["Перехват FUSE / WAL hooks"]
            RA["Raft leader<br/>собственный ledger"]
            CA --> RA
        end
        PGA -->|"WAL writes / flush"| CA
    end
    subgraph B["Узел B — текущая standby"]
        direction TB
        PGB["PostgreSQL standby<br/>walreceiver → pg_wal → startup / redo"]
        subgraph DB["pg_raft_node B"]
            RB["Raft follower<br/>собственный ledger"]
            WB["После Raft commit / apply<br/>материализованный raft/wal"]
            SB["Локальный C++ sender<br/>WalSenderServer / WalSender"]
            RB --> WB --> SB
        end
        SB -->|"PG physical replication protocol<br/>локальный Unix socket"| PGB
    end
    A -->|"Собственные Raft RPC<br/>WAL payload между машинами"| B
```

Внутренние рамки — процессы `pg_raft_node`. Стрелки показывают путь WAL; **подключение инициирует PG walreceiver к локальному sender**, а данные идут обратно. Два раскрытых узла — фрагмент кластера, не двухузловой кворум. Клиентский proxy, остальные участники, обратные ACK и отдельный канал `SyncAcker` здесь опущены; показанная материализация требует решения Raft commit.

`Node::write_standby_config` создаёт `standby.signal` и задаёт `primary_conninfo` с Unix socket локального `WalSenderServer`. Поэтому standby использует штатный клиентский механизм физической репликации, а совместимую серверную сторону реализует демон Dirac. Это реализация поставщика WAL, не полноценный SQL primary: настоящий PG primary исполняет SQL на узле Raft-лидера после PG promotion. [Создание локального sender и запуск standby](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L321-L356), [настройка подключения](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L456), [Unix listener демона](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.cc#L35-L88).

**Итого: между машинами — собственный Raft; от демона к его локальной standby — PG physical replication protocol.** Штатный PG `walreceiver` получает поток и записывает WAL; redo выполняет отдельный процесс `startup/recovery`. Полученный standby WAL повторно в Raft не публикуется: tracker публикует новые записи только в режиме лидера. Граница выдачи определяется применённым Raft-состоянием; файлы `raft/wal` не выдаются без ограничения диапазона. [Подробности границы и режимов](commit-barrier-analysis.ru.md#replication-mechanism).

В FUSE + `sync_rep` есть ещё один локальный поток: native PG walsender primary → `SyncAcker` внутри его демона. Это канал освобождения ожидания COMMIT, а не межузловая доставка WAL и не источник WAL для показанной PG standby. В hooks + `sync_rep` вместо него используется запрос `C` к демону.

Ответ на SQL `COMMIT` возвращает сам PostgreSQL. В его путь flush/SyncRep встроено ожидание Raft commit; завершения PG redo на других узлах это ожидание не требует.

## Как соотносятся журналы

| Хранилище | Роль |
|---|---|
| **Raft ledger** | Собственный журнал с Raft term/index, операциями над WAL и соответствующими байтами. Его запись не обязана совпадать с одной полной записью PG WAL. |
| **`raft/term`, metadata** | Отдельные служебные данные: текущий term и голос, состояние для compaction и восстановления ledger. |
| **`raft/wal`** | Производные WAL-сегменты и timeline history. В обычном пути `apply_entries` материализует здесь только записи по Raft commit index включительно. |
| **PG `pg_wal`** | WAL, с которым работает сам PostgreSQL: primary пишет его через выбранный перехват, standby получает его от локального replication server. В FUSE-режиме каталог под монтированием хранится в `pg/pg_wal`. |
| **PGDATA** | Страницы и служебное состояние самой базы; их изменяет PostgreSQL. Перестройка WAL не равна восстановлению всего PGDATA. |

**Raft apply здесь означает материализацию WAL-операций, а PG redo — применение WAL к страницам базы.** Это разные этапы. Штатный локальный sender продвигается по `flushed_lsn` из применённого Raft-состояния; перед promotion код отдельно выдаёт standby WAL до `wal_end` этого состояния.

Raft term/index и PostgreSQL timeline/LSN — разные координаты. Проект не добавляет Raft term в каждую штатную запись PG WAL.

## От Raft-лидера к PG primary и обратно

**Кто меняет роль:** callbacks Raft будят transition thread локального `pg_raft_node`. Standby → primary выполняется штатным promotion: сам PG останавливает walreceiver и удаляет `standby.signal`. Primary → standby требует остановки PG, подготовки WAL, повторного создания `standby.signal`, записи локального `primary_conninfo` и нового запуска. [Полная последовательность, события запуска и таблица конфигурации](architecture-analysis.ru.md#pg-role-transitions).

1. **Старт:** при отсутствии пригодного PGDATA узел восстанавливает backup; PostgreSQL запускается как standby локального replication server. Роль primary появляется позднее, после выборов и отдельного процесса promotion. В PreVote-пути отставание replay локального PG может временно отложить самовыдвижение.
2. **Promotion:** код ждёт получения и flush локальной standby до `wal_end` применённого Raft-состояния, устанавливает согласованные timeline history, вызывает PG promote и ждёт выхода из recovery. Новая timeline должна пройти Raft commit. Затем код пытается выполнить `CHECKPOINT`, подключает `SyncAcker`, если нужен, и выставляет `serving=true`. Ошибка checkpoint только логируется и не блокирует переход к обслуживанию.
3. **Маршрутизация:** прокси получает статусы через HA-соединения и выбирает единственный узел, сообщающий `serving` — признак лидера, готового обслуживать PG. Победа на выборах сама по себе ещё не делает узел доступным через основной порт прокси.
4. **Потеря лидерства / rejoin:** callback блокирует tracker и убивает локальный PostgreSQL. Затем узел перестраивает `pg_wal` из `raft/wal` и перезапускает PG как standby; при нехватке нужного WAL использует backup. После нечистого завершения marker `running` также запускает перестройку WAL. В проверенном пути rejoin `pg_rewind` не вызывается.

## Backup, snapshot и сокращение журнала

Первый backup создаёт `pg_raft_initdb`; последующие берутся с работающей standby через `pg_basebackup` и проходят проверку. `DirBackupStore` хранит их в заданном каталоге файловой системы; восстанавливающимся узлам нужен доступ к этим backup. Это отдельный путь передачи состояния, а не содержимое обычного AppendEntries. Удержание ledger/WAL связано с последним backup и redo-позицией локального PG.

**Raft InstallSnapshot не переносит готовый PGDATA:** передаёт ledger-файл с граничным состоянием и записями. Установка выставляет `needs_backup`; узел восстанавливает физический backup и догоняет журнал. Пока backup не стыкуется с сохранённым WAL, флаг остаётся установленным и узел не начинает собственные выборы. Это согласование двух частей восстановления, а не атомарная установка единого снимка базы. Флаг не запрещает голосование и репликацию и не делает узел learner. [Координаты восстановления и выполненные проверки](architecture-analysis.ru.md#initial-state).

**Состав фиксирован:** ID и кворум задаются `config.servers`; безопасной онлайн-реконфигурации нет. Возврат прежнего ID с backup и передача лидерства не добавляют и не удаляют участников. [Обоснование по коду](architecture-analysis.ru.md#membership).

## Значение для PGiraffe

Проект показывает конкретный способ поставить **границу согласования перед выдачей WAL на standby** и встроить ожидание кворума в путь WAL flush/commit primary. SQL на primary выполняется и изменяет страницы до согласования порождённого WAL; описанная граница сама по себе не доказывает корректное исправление этих страниц после отбрасывания неподтверждённого хвоста.

**По умолчанию `leader_sync=false` и `follower_sync=false`: подтверждение кворума не требует дисковой синхронизации ledger на пути ACK.** Вариант FUSE + `sync_rep` допускает прерывание ожидания кворума. Настройки PG тоже существенны: `synchronous_commit=off` допускает ранний ответ клиенту, а `local/off` не включают ожидание SyncRep. Устойчивость PGDATA после отбрасывания хвоста и при прерванном restore требует отдельных проверок. Подробности — в [архитектурном разборе](architecture-analysis.ru.md), краткие выводы и ограничения — в [досье](README.ru.md).

Подробный [разбор Raft commit barrier](commit-barrier-analysis.ru.md) уточняет достижимость перехвата, `wal_sync_method`, локальные/архивные пути recovery и synthetic feedback `SyncAcker`. В его рамках собраны PG18.7 и C++-компоненты; прошли 56 компонентных тестов и штатный трёхузловой тест во всех четырёх режимах. Это не проверка потери питания или полного repair PGDATA.

## Основание описания

Исследована ревизия [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef), 2026-12-18. Первоначальный overview перепроверен по исходному коду; результаты последующей сборки и проверок приведены в разборе commit barrier выше.

- Состав node и программы: [node/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/Jamfile#L1-L35), [proxy/Jamfile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L21-L29).
- Создание исходной базы и backup: [init_cluster](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L48-L108).
- Запуск узла, восстановление из backup и локальный sender: [Node::start](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L195-L357).
- Закрытие соединений к прежнему primary: [Proxy::on_primary_change](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457).
- Режимы перехвата и ожидания: [Config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81); загрузка модуля и подключение standby — [Node::write_standby_config](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L456).
- Перехват FUSE: [write/fsync](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/wal_fuse_ops.cc#L86-L125); установка hooks: [_PG_init](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L251-L284).
- Монтирование FUSE или подключение обычного каталога WAL: [Node::attach_wal](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L765-L793); изменения ядра в hooks-режиме: [полный патч PostgreSQL](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch).
- Публикация WAL лидером и ожидание commit: [NodeWalTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L56-L204).
- Формат WAL-команд: [wal_types.h](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L1-L94); материализация после Raft commit: [apply_entries](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1225-L1274).
- Продвижение локального WAL sender: [Node::on_applied](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L470-L478), [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L667).
- Выборы, пустая запись и commit: [make_leader / RequestVote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L593-L754), [PreVote](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1091-L1145), [commit](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1208-L1223), [кворум](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L1-L35).
- Служебное состояние: [TermFile](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1842-L1963); завершение promotion и fencing/rejoin: [promotion](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L670-L740), [step-down](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514), [rejoin](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L805-L849).
- Выбор обслуживающего узла прокси: [LeaderTracker](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L117).
- Backup и retention: [создание](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L977-L1043), [restore](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L429), [retention](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L570-L590), [compaction](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1310-L1385).
- Физический backup и его хранилище: [PgInstance](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L446), [DirBackupStore::get](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L223-L238).
- Установка snapshot и запрет собственных выборов: [install](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L780-L869), [make_candidate](https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L558-L591).
