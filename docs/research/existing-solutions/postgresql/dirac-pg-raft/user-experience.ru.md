# Пользовательский опыт

[English](user-experience.md) | Русский

**Статус:** разбор кода и точечные проверки, 2026-12-21. Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`; PostgreSQL/libpq 18.7. **Код** означает установленный механизм; **проверено** — наблюдение в указанном сценарии; **не проверено** — оставшуюся гарантию. Совместимость всех драйверов и отказоустойчивость целиком не установлены.

## Краткий бриф

**Приложение подключается обычным PostgreSQL-драйвером к постоянному адресу основного порта `pg_raft_proxy`. Прокси выбирает primary по полученному статусу `leader + serving` и связывает соединение с одним PG backend; SQL и состояние сессии обслуживает PostgreSQL. Когда proxy обнаруживает смену primary или теряет однозначный маршрут, он закрывает соединения основного порта с прежним узлом. Клиент переподключается по тому же адресу, инициализирует новую сессию и самостоятельно решает вопрос повтора операции.** [Маршрутизация][route], [TCP relay][bridge], [статус][tracker], [закрытие][close].

Близость к одиночному PG подтверждена для обычных операций выбранного libpq-сценария. Единый адрес не обеспечивает непрерывность сессии, прозрачное продолжение транзакции или определение исхода потерянного COMMIT. Это основные дополнительные обязанности приложения относительно непрерывно работающего одиночного PostgreSQL.

## Стандартный пользовательский сценарий

1. Получить адрес proxy, порт, имя БД и обычные PG-реквизиты доступа. Специальный Raft-драйвер или клиентский API не требуется в исследованном SQL-пути.
2. Открыть соединение. Proxy выбирает единственный узел, сообщающий `leader + serving`; `serving` выставляется после подготовки PG primary, включая promotion и согласование timeline. [Выбор][tracker], [готовность PG][promote].
3. Выполнять обычный SQL, использовать `BEGIN`/`COMMIT`/`ROLLBACK`, параметры и состояние сессии. Proxy пересылает байты, не разбирает SQL и не является пулером; один frontend связан с одним backend. [Код][bridge].
4. Получить ответ PostgreSQL. Для записей различать результат SQL и успешный COMMIT; условия подтверждения зависят от capture/wait и настроек ниже.
5. При разрыве отбросить непригодное соединение, подключиться снова к тому же адресу, повторить инициализацию сессии. Повтор бизнес-операции требует отдельного решения о её исходе и допустимости дублирования.

Обычная строка libpq; значения и таймаут здесь иллюстративны:

```text
host=<proxy-host> port=<proxy_pg_port> dbname=<db> user=<user> connect_timeout=10
```

| Точка подключения | Поведение |
| --- | --- |
| `proxy_pg_port` — по умолчанию 5432 | Основной адрес приложения; новые соединения направляются на выбранный primary. SQL-чтения автоматически на standby не распределяются. |
| `proxy_pg_port + 1 + i` | Фиксированный маршрут на `servers[i]` независимо от роли. Можно намеренно читать standby, но этот порт не следует за primary. |
| `servers[i].hostname:pg_port` | Прямой доступ к конкретному PG с обходом proxy. Обнаружение роли и выбор адреса остаются клиенту. |

[Порты][ports], [маршруты][route]. Опциональный libpq `target_session_attrs=read-write` проверяет пригодность PG-сессии для записи, но не подтверждает полномочия лидера Raft. [Семантика PG][session-attrs].

**Доступ и TLS.** Аутентификацию выполняет PG по своим ролям и `pg_hba.conf`; proxy создаёт новое TCP-соединение к PG, поэтому сетевым клиентом для PG является proxy. TLS проходит до PostgreSQL без завершения на proxy. В точечной проверке прошли SCRAM и `sslmode=verify-full`, отказ при неверном пароле/имени сертификата и новое TLS-подключение после handover. Сертификат с подходящим именем endpoint был явно настроен на всех трёх тестовых PG. Это проверка конкретной конфигурации, не автоматическая настройка сертификатов продуктом. GSS, клиентские сертификаты и ротация не проверены. [TCP-путь][bridge], [настройки PG][pg-config], [TLS-проверка имени][tls-name], [результаты](experiments/user-experience/results.json).

## Сессия и совместимость

Следующая таблица опирается на [новый реальный PG/libpq-прогон](experiments/user-experience/README.ru.md): hooks + `fsync`, оба ledger sync-флага true, epoll, управляемый `stepdown`.

| Функция | Обычная работа: проверено | После переподключения: проверено / действие приложения |
| --- | --- | --- |
| Транзакции | INSERT/COMMIT, явный ROLLBACK; другое соединение видит подтверждённые строки | Проверены ID и значения трёх подтверждённых строк; INSERT без COMMIT отсутствует. Открытая транзакция не продолжается. |
| Session GUC и temporary table | Значение и таблица сохраняются в той же сессии | Сессионный SET не переносится; проверенный custom GUC и temp table отсутствовали. Заново выполнить session setup и создать необходимые временные объекты. |
| Prepared statements | SQL `PREPARE` и протокольные `PQprepare`/`PQexecPrepared` работают; `PQexecParams` возвращает ожидаемый результат | Statements отсутствуют; обращение к прежнему протокольному имени дало `26000`. Драйвер/приложение должен подготовить их заново. |
| Курсор `WITH HOLD` | FETCH продолжился после COMMIT в прежней сессии | Курсор отсутствует; FETCH дал `34000`. Для продолжения обхода данных нужен прикладной способ возобновления. |
| Session advisory lock | Другой backend не смог получить занятый lock | Новый primary позволил получить тот же lock; прежнее владение не переносится. Это не доказательство корректности распределённого mutex при partition. |
| LISTEN/NOTIFY | Уведомление получено через libpq | В новой сессии нет подписок; после нового LISTEN уведомление снова получено. Механизм восстановления пропущенных событий не установлен. |
| COPY | Text COPY FROM STDIN и TO STDOUT прошли через proxy | Прерывание COPY при failover отдельно не испытано; автоматического возобновления в relay нет. |
| Отмена обычного запроса | Отмена `pg_sleep` через отдельный libpq CancelRequest дала `57014`; соединение осталось рабочим | Отмена во время переключения не проверена. Отмену ожидания COMMIT см. отдельно ниже. |

Сессионная принадлежность prepared statements, курсоров, LISTEN и advisory locks соответствует штатному PG. Transaction advisory locks освобождаются при завершении транзакции; они не являются сессионным lock из проверки. [Prepared][pg-prepare], [cursor][pg-cursor], [LISTEN][pg-listen], [advisory locks][pg-locks].

**Предел совместимости.** Проверены libpq18.7, блокирующие текстовые параметры и text COPY. Для Asio/io_uring ожидается тот же протокольный контракт по коду relay и прежним echo-тестам, но весь этот PG-сценарий на них не выполнялся. JDBC, Npgsql, psycopg, ORM, pipeline mode, binary COPY/параметры, replication connections и все специальные SQL-функции этим прогоном не сертифицированы.

**Данные вне WAL (вывод по модели).** Изменения данных `UNLOGGED`-таблиц не журналируются в WAL и штатно не реплицируются в standby. Рассмотренный путь Dirac согласует WAL-операции, поэтому он не обеспечивает перенос содержимого таких таблиц между PG-узлами. Совместимость клиентского протокола не расширяет эту гарантию; отдельный UNLOGGED failover не проверялся. [Семантика PG][pg-unlogged], [содержимое Raft-журнала][wal-payload].

**Видимое различие engines — разрешение адресов (код).** Asio запускает resolver для каждого нового upstream-соединения. Epoll/io_uring сохраняют первый успешно разрешённый адрес PG и повторяют resolve, только пока адрес отсутствует (`len==0`); сброса этого кеша при обычной connect-ошибке в проверенном пути нет. Поэтому при смене IP за backend hostname повтор клиентского подключения сам по себе не доказывает обновление адреса в proxy. DNS-переключение отдельно не воспроизводилось. [Asio][route], [epoll][epoll-dns], [io_uring][uring-dns], [общий resolver][resolve].

## Что означает подтверждение записи

**Ответ на SQL, WAL COMMIT record, Raft commit, disk sync и PG replay — разные события.** SQL уже изменяет страницы в памяти; даже COMMIT record может существовать до кворума. Обычный синхронный путь PG делает `XLogFlush → отметка XID committed → SyncRepWaitForLSN`, сохраняя XID в ProcArray и блокировки до выхода из ожидания. [Порядок PG][pg-commit], [подробный разбор](commit-barrier-analysis.ru.md#commit-record-before-quorum).

| Режим Dirac | Где обычный COMMIT с `synchronous_commit=on` ждёт Raft | Существенное условие для приложения |
| --- | --- | --- |
| FUSE + `fsync` | Перехваченный WAL flush завершается после Raft commit/apply | Требуются действующий capture и поддерживаемый путь flush. Обычная отмена не доказана как способ немедленно прервать это ожидание. |
| Hooks + `fsync` | WAL flush hook ждёт ответ демона о commit/apply | Контролируемая проверка PG удержала F-wait и при cancel; это не весь fault-сценарий кластера. |
| FUSE + `sync_rep` | Native SyncRep/walsender ждёт синтетический `SyncAcker` | Native cancel способен отпустить ожидание уже локально зафиксированной транзакции с warning до подтверждения репликации; это следует из caller и отдельного PG probe. |
| Hooks + `sync_rep` | Custom commit hook ждёт согласования заданного LSN | В проверке ожидания C отмена не завершила wait. `synchronous_commit=local/off` обошёл C-hook. |

[Tracker][barrier], [hook][hook], [caller hook][hook-caller], [native cancel][pg-sync-cancel], [результаты контролируемых PG probes](experiments/commit-barrier/native-results.json). F/C-probes используют endpoint вместо Raft; их нельзя выдавать за четыре полноценных PG fault-теста. Сам по себе обычный query cancel из предыдущей таблицы не устанавливает поведение COMMIT wait.

**Условия сохранности.** С `synchronous_commit=off` успешный ответ может предшествовать WAL flush даже в `fsync`-режиме; в `sync_rep` значение `local` тоже снимает отдельное ожидание кворума. Proxy не запрещает такие SET. При действующем барьере ACK означает согласование соответствующего префикса, но устойчивость большинства к потере питания требует ledger sync; `leader_sync` и `follower_sync` по умолчанию false. Включение обоих — необходимое условие исследуемого строгого режима, а не завершённое доказательство power-loss recovery. [Настройки][sync-config], [PG commit][pg-commit].

Raft ACK не ждёт replay других PostgreSQL. Синтетический `apply` feedback в FUSE + `sync_rep`, в том числе при выборе PG `remote_apply`, не означает redo на другой PG-ноде; custom hook тоже ждёт Raft, не чужой PG replay. В `sync_rep` остаётся отдельный незакрытый вопрос восстановления speculative PGDATA. [ACK][acker], [hook][hook], [границы восстановления](design-takeaways.ru.md).

## Чтения и согласованность

- **Через основной порт:** SQL-чтение идёт тому же PG backend, что и запись; разбор SQL или отдельный read routing отсутствуют. На неизменном primary действуют MVCC и выбранный уровень изоляции PG. Read-your-writes в новом обычном снимке подтверждён проверенными строками, включая новое подключение после handover; это не проверка всех уровней изоляции и отказов.
- **Через fixed-node порт:** standby воспроизводит WAL с отставанием. В первоначальной проверке после подтверждённого создания таблицы запрос на standby получил `42P01`; последующие прогоны также зафиксировали начальное отсутствие схемы, затем дождались replay и проверили содержимое трёх строк. После catch-up попытка INSERT дала `25006`. Ни свежесть данных, ни свежесть схемы от одного ACK primary не следуют. [Наблюдения](experiments/user-experience/results.json).
- **Линеаризуемость при отказах:** SQL-путь не выполняет quorum/ReadIndex-проверку перед каждым чтением. Proxy выбирает backend по периодическому статусу; новый запрос в уже открытой сессии не проходит повторную маршрутизацию. При обработанной потере роли Node останавливает PG, но это не доказательство fencing при паузе демона или частичной partition. Отсутствие ReadIndex/lease-протокола установлено по коду; оно уже не является только пробелом тестов. Конкретный исход чтения со старого primary требует отдельного наблюдения. [Протокол и ограничения](source-verification.ru.md#client). [Tracker][tracker], [relay][bridge], [fencing][fence].

## Отказы: что видит приложение

| Сценарий | Автоматическое действие системы | Наблюдение клиента | Действие приложения | Условия и основание |
| --- | --- | --- | --- | --- |
| Новое подключение без готового primary | TCP удерживается до маршрута или deadline; при нуле/нескольких `serving` маршрута нет | При появлении маршрута подключение продолжается; при истечении окна без маршрута закрывается. Таймаут драйвера может сработать раньше | Выбрать общий бюджет ожидания и повторять подключение по своей политике | Код: `failover_window=30s` по умолчанию; echo-тесты трёх engines используют окно 3s. Это не SLA failover. [Options][options], [test][proxy-test] |
| Потеря HA-статуса primary при ещё доступном PG | Если закрытый HA-канал оставил proxy без однозначного primary, tracker снимает маршрут и main-port bridges закрываются | Возможен разрыв SQL-соединения без самостоятельного отказа PG | Переподключиться после восстановления маршрута; учитывать зависимость от управляющего канала | Вывод по коду, отдельно не воспроизводилось. [Tracker][tracker], [close][close] |
| DNS/connect к выбранному PG не удался | Proxy закрывает соединение | Сетевая ошибка; серверный SQLSTATE может отсутствовать | Переподключиться; не считать запрос автоматически повторённым | Upstream `connect_timeout=5s` по умолчанию. [Route][route] |
| Смена primary, idle-соединение | Старый main-port bridge закрывается | В PG/libpq-прогоне следующая операция: fatal result, CONNECTION_BAD, без SQLSTATE | Создать новое соединение и session setup | Проверено для controlled handover; не универсальная ошибка всех драйверов. [Результаты](experiments/user-experience/results.json) |
| Запрос выполняется | Старое соединение закрывается, PG старого primary останавливается после обработки потери роли | В проверке `pg_sleep` оборвался; для другого запроса разрыв сам по себе не устанавливает исход транзакции | Отделить потерю связи от доказанного rollback | PG-прогон и код [close][close], [fence][fence] |
| Открытая транзакция без отправленного COMMIT | Сессия не переносится | В проверке неподтверждённый INSERT отсутствует после reconnect | Начать новую транзакцию; повторять целиком только при допустимых внешних эффектах | Проверено; не эквивалент потерянному ответу COMMIT |
| COMMIT отправлен, ответ потерян | В SQL-пути нет журнала клиентских результатов или дедупликации | По одному разрыву нельзя отличить commit от отсутствия commit | Проверить бизнес-результат по устойчивому ID либо применять заранее спроектированную идемпотентность | Вывод из relay; lost-reply injection не выполнен. [Bridge][bridge] |
| Кворум недоступен | Соответствующее ожидание записи не получает commit; при потере роли tracker fenced | Возможны ожидание/разрыв; немедленный cancel и фиксированная задержка не гарантированы | Иметь ограниченный прикладной бюджет; timeout не считать доказательством rollback | Raft/tracker и F/C-probes, не полный PG partition. [Проверки](experiments/commit-barrier/README.ru.md) |
| Fixed-node/direct endpoint | Адрес остаётся привязан к узлу; primary-change callback fixed-пары не переносит | Возможны старая standby, отказ read-only или разрыв от остановленного PG | Самостоятельно проверить назначение и допустимость отставания | Код и echo-тест; PG standby проверена отдельно. [Route][route], [test][proxy-test] |
| Сам proxy недоступен | В реализации нет миграции его sockets/сессий на другой proxy | Недоступность общего endpoint | Использовать внешний механизм доступности endpoint, если он предусмотрен развёртыванием | Собственной proxy HA нет по описанному дизайну; отдельный отказ не воспроизводился. [Документация проекта][proxy-design] |

libpq `connect_timeout` — клиентский предел подключения, отдельный от proxy `connect_timeout` и `failover_window`; он может истечь раньше 30 секунд. Ни один из них не равен максимальному времени COMMIT. [Документация libpq][client-timeout]. Разрыв TCP не порождает обязательный SQL ErrorResponse от proxy; не назначаем ему единственный SQLSTATE. Повторное подключение создаёт новую PG-сессию и не воспроизводит прошлые SQL-команды. [Relay][bridge], [libpq reset][pg-reset].

## Оценка для PGiraffe

| Продуктовый вектор | Полезный приём / установленное ограничение | Вывод для нас |
| --- | --- | --- |
| Простое подключение | Один основной endpoint и обычный libpq; приложение не выбирает лидера | Скрывать topology и выбор роли от обычного SQL-клиента. Доступность самого endpoint тоже входит в контракт. |
| Естественная сессия | Постоянная связь frontend/backend сохраняет штатные session features во время работы | Оценивать совместимость реальными сценариями, включая протокольные prepared statements, COPY и cancel. |
| Переключение | Тот же адрес работает после reconnect, но старая сессия прекращается | Чётко определить обязанности драйвера/приложения по reconnect, session setup и повтору транзакции. |
| Понятные гарантии | ACK зависит от wait/GUC/sync; standby может отставать даже по схеме | Согласовать пользовательский контракт с настройками и не подменять replay подтверждением доставки. |
| Безопасный повтор | Потерянный COMMIT outcome и дедупликация остаются приложению | Рассматривать идентификацию операции и способ выяснить исход отдельно от маршрутизации соединений. |

Одиночный PG после собственного crash/restart тоже теряет сессии. Поэтому сам разрыв при failover ещё не означает, что Dirac хуже одиночного PG; различие с непрерывной single-node работой и границы автоматизации нужно описывать явно. Производительность и удобство других драйверов здесь не измерялись. Основание оценки — [продуктовые принципы, §1](../../../../project-principles.ru.md).

## Покрытие и открытые вопросы

Новый [UX-прогон](experiments/user-experience/README.ru.md) проверил обычные операции и controlled handover в одной конфигурации; прежний [lifecycle-прогон](experiments/lifecycle/README.ru.md) независимо проверял открытую транзакцию и новую сессию. Старые `proxy_test` — настоящий Raft с echo backends в трёх engines; четыре node-smoke режима — PG и pgbench со значениями sync по умолчанию. Это разные основания, не полная матрица совместимости.

Открыты: потерянный ответ COMMIT и прикладные повторы; partial partition/пауза демона и старый primary; поведение других драйверов и исключений; полный протокольный набор/TLS-конфигурации; прерывание COPY; power loss и repair PGDATA. Новые проверки не воспроизводят Figure 8 и не доказывают линеаризуемость SQL-чтений.

Смежные материалы: [архитектурный бриф](analysis-brief.ru.md), [commit barrier](commit-barrier-analysis.ru.md), [путь администратора](admin-experience.ru.md).

[ports]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L96-L101
[options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L7-L35
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[route]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L294-L382
[bridge]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L125-L185
[close]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L449-L457
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[pg-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L83-L126
[barrier]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[hook]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/pg_raft_wal/pg_raft_wal.c#L187-L211
[hook-caller]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/patch_files/postgresql-18.7-pg-raft-wal-hooks.patch#L150-L159
[acker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L212-L244
[sync-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L49-L81
[proxy-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy_test.cc#L111-L277
[proxy-design]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L28-L40
[pg-commit]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1502-L1567
[pg-sync-cancel]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L294-L325
[pg-prepare]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/prepare.sgml#L62-L69
[pg-cursor]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/declare.sgml#L211-L218
[pg-listen]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/listen.sgml#L45-L59
[pg-locks]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/mvcc.sgml#L1539-L1555
[client-timeout]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L1434-L1446
[session-attrs]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L2323-L2350
[tls-name]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L1746-L1766
[pg-reset]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/libpq.sgml#L717-L735
[epoll-dns]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/epoll_relay.cc#L157-L175
[uring-dns]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/uring_relay.cc#L157-L175
[resolve]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/relay_util.h#L24-L42
[pg-unlogged]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/ref/create_table.sgml#L207-L217
[wal-payload]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/wal_types.h#L68-L104
