# Условия сравнения и контракты ошибок

[English](settings.md) · [Реестр](README.ru.md)

**Это аналитические профили, не запущенные конфигурации.** Значения ниже выбраны для сопоставимости; они не являются измерениями, defaults всех продуктов или проверенным deployment recipe. Точные версии и статусы исходников — [реестр источников](sources.ru.md). Все досье наследуют эти условия и указывают свои отличия.

## Общая база

| Условие | Выбранный профиль |
| --- | --- |
| Данные | PG 18.7: один primary и две физические standby; локальные копии PGDATA, потоковый WAL; `fsync=on`, `full_page_writes=on`, `wal_level=replica` |
| Приложение | C-приложение через libpq 18.7; без скрытых ORM-retries; simple/extended protocol, async I/O явно управляется приложением |
| Прямое подключение | Статический список pg1,pg2,pg3; `target_session_attrs=read-write`; `connect_timeout=3` секунды на отдельную попытку host/address, не на весь failover |
| Через пулер | Один выбранный клиентский endpoint; `target_session_attrs=any` у libpq. Проверка роли выполняется явно выбранным маршрутизатором, а не подразумевается от имени endpoint |
| Базовый пул | S=session на каждом звене; T=transaction рассматривается отдельно. Отключены автоматическое SQL read splitting, виртуальные транзакции и экспериментальная LISTEN-pinning |
| Базовая репликация | ASYNC: `synchronous_commit=on`, `synchronous_standby_names` пуст; Patroni `synchronous_mode=off`. Ответ COMMIT означает локальную устойчивость, а не наличие на выбранной будущей standby |
| PG timeouts | Для сравнения `statement_timeout=30s`, `idle_in_transaction_session_timeout=60s`; клиент ведёт собственный общий deadline |
| Границы нагрузки | Одна логическая БД и пользователь app; PG `max_connections=100`; пул 20 backend-соединений на исследуемую пару db/user/endpoint. Это не общий лимит всех маршрутов |

[PG-CONNECT](sources.ru.md#pg-connect) [PG-COMMIT](sources.ru.md#pg-commit) [PG-SYNC](sources.ru.md#pg-sync) [PB-POOL](sources.ru.md#pb-pool) [OD-DETACH](sources.ru.md#od-detach)

## Аутентификация и TLS

**Выбранный профиль:** TCP с TLS на каждом SQL-участке; libpq проверяет сертификат и имя первого сервера (`sslmode=verify-full`), пулер отдельно проверяет сертификат/имя своего следующего сервера. Каждый пулер завершает входящий TLS и создаёт независимое исходящее соединение: это не единый TLS-туннель клиент–PG. На всех звеньях сохраняется логическое имя app, без forced-user mapping; выбран SCRAM-вход с заранее настроенными frontend и backend credentials. Не предполагаем, что одного SCRAM-verifier достаточно для любого downstream login. В PgBouncer задаются отдельные client/server TLS settings и auth_file, в Odyssey — listen TLS, правило authentication и storage TLS/credentials. Auth-query и внешний identity provider в базу не входят. Это условия модели, а не проверенный конфигурационный файл; совместимость точных auth/сертификатных настроек двух пулеров остаётся O1. Ошибка сертификата, frontend auth или downstream auth может прервать вход на разных этапах; успешный вход в пулер не означает готовность нового PG backend.

[PG-CONNECT](sources.ru.md#pg-connect) [PB-AUTH](sources.ru.md#pb-auth) [PB-TLS](sources.ru.md#pb-tls) [OD-AUTH](sources.ru.md#od-auth)

## Пулеры и маршруты

**Odyssey:** storage содержит PG endpoints; TSA `read-write` на RW-маршруте. `maintain_params=yes`; S использует очистку backend перед переиспользованием, T+prepared — отдельный профиль с `pool_reserve_prepared_statement=yes`. Не предполагаем, что `DISCARD ALL` и кеши prepared совместимы при любой конфигурации. `pool_pin_on_listen=no`, `auto_route_ro_on_standby=no`, `virtual_processing=no` в базе. Пуловая очередь: `pool_timeout=10000` ms; `backend_connect_timeout_ms=3000`, клиентский login budget 15s. Интервал role cache выбираем 1000ms (`endpoints_status_poll_interval`), а не считаем TSA мгновенным мониторингом.

**PgBouncer:** один текущий PG host для RW. Базовый маршрут M: после смены primary оператор обновляет host и выполняет RELOAD; этот человеческий этап не имеет конечного автоматического RTO. Это конкретизация минимального состава, а не утверждение, что все инсталляции PgBouncer используют ручное переключение. Маршрут A через отдельный HAProxy/VIP/DNS-controller может автоматизировать этап, но такой компонент и его контракт нужно исследовать отдельно; один список hosts не заменяет его. Для сравнения: `query_wait_timeout=10s`, `server_connect_timeout=3s`, `server_login_retry=1s`, `client_login_timeout=15s`, `query_timeout=0`, `server_fast_close=0`, T `max_prepared_statements=200`. В S смена host не обязана немедленно отсоединить старый backend; принудительное закрытие ускоряет переключение ценой разрыва клиента.

[OD-TSA](sources.ru.md#od-tsa) [OD-ATTACH](sources.ru.md#od-attach) [OD-GUC](sources.ru.md#od-guc) [OD-PREP](sources.ru.md#od-prep) [OD-CONFIG](sources.ru.md#od-config) [PB-HOST](sources.ru.md#pb-host) [PB-RELOAD](sources.ru.md#pb-reload) [PB-FAST](sources.ru.md#pb-fast) [PB-TIMEOUT](sources.ru.md#pb-timeout)

**Два пулера:** базовый S/S. В параллельной топологии приложение выбирает один из двух endpoints; продукты не перемещают клиентов между собой. В цепочке Odyssey→PgBouncer внутренний PgBouncer расположен на каждом PG-узле, закреплён за локальным PG и работает в S: проверка TSA внешнего Odyssey и последующий SQL относятся к одному конечному PG. В цепочке PgBouncer→Odyssey внешний PgBouncer направлен в один стабильный endpoint Odyssey, который выбирает primary. Цепочки — архитектурный вывод A по протокольной композиции, не протестированная vendor reference architecture. Передача cancel, startup metadata и нестандартных параметров через оба звена остаётся отдельной границей доказательства.

## Управление ролями и долговечность

**Manual:** никакой из пулеров не выполняет promotion. Оператор должен определить пригодную копию, исключить прежний primary из записи, выполнить promotion и обновить адреса. История и RTO зависят от этой процедуры; исследование не приписывает оператору автоматическую гарантию сохранения всех ACK. Неиспользуемый etcd не добавляет управление: потеря его кворума сама по себе не меняет SQL-путь.

**Patroni:** три агента; etcd — три голосующих member; альтернативный H — три Consul server и клиентский Consul agent на каждом PG-узле, API v1, `consistency=consistent`, `register_service=false`. В базе `ttl=30s`, `loop_wait=10s`, `retry_timeout=10s`, `maximum_lag_on_failover=1048576`, `check_timeline=true`, `failsafe_mode=false`, `watchdog.mode=off`, paused выключен; rewind включён при выполненных предпосылках, иначе требуется reinitialize. Это выбранные параметры, а не доказанная верхняя граница failover. Consul backend задаёт session `behavior=delete`, `lock_delay=0.001`; стандартный Consul lock-delay 15s нельзя добавлять к RTO этой реализации.

**Допустимость failover:** Patroni сопоставляет локальный LSN с последней опубликованной позицией, проверяет timeline и ответы peers; в активном синхронном режиме дополнительно ограничивает кандидатов sync-составом. `maximum_lag_on_failover=1048576` не означает абсолютный RPO ≤1 MiB: после последней публикации primary мог принять новые writes. Нет подходящего кандидата — нет обещанного автоматического promotion. REST-недоступность peer и SQL-недоступность узла различаются.

[PAT-CANDIDATE](sources.ru.md#pat-candidate) [PAT-PEER](sources.ru.md#pat-peer) [PAT-SWITCH](sources.ru.md#pat-switch) [PAT-DEMO](sources.ru.md#pat-demo)

**SYNC-вариант:** PG `synchronous_commit=on`; в Patroni `synchronous_mode=on`, `synchronous_mode_strict=true`, `synchronous_node_count=1`. Отсутствие нужной реплики блокирует ACK вместо автоматического ослабления гарантии. Это условная политика для штатного автоматического выбора кандидата, не гарантия при принудительном выборе отставшей реплики, пользовательском отключении synchronous_commit, отмене sync wait или потере всех носителей ACK. В manual SYNC выбран `synchronous_standby_names=FIRST 1 (pg1, pg2, pg3)` с соответствующими application_name standby; пригодность нового primary всё равно определяет отдельная ручная процедура. `remote_apply` — дополнительное ожидание replay выбранной sync-реплики, не обещание свежести любой standby.

[PAT-DCS](sources.ru.md#pat-dcs) [PAT-ROLE](sources.ru.md#pat-role) [PAT-DEMO](sources.ru.md#pat-demo) [PAT-REJOIN](sources.ru.md#pat-rejoin) [PAT-FAILSAFE](sources.ru.md#pat-failsafe) [PAT-CONSUL](sources.ru.md#pat-consul) [PAT-CONSUL-LOCK](sources.ru.md#pat-consul-lock) [CONSUL-KV](sources.ru.md#consul-kv) [PG-SYNC](sources.ru.md#pg-sync)

## Ошибки, таймауты и результат операции

| Источник | Наблюдение | Действие приложения |
| --- | --- | --- |
| PG SQL ERROR | `25P02` — транзакция уже aborted; `25006` — запрещённая запись в read-only-транзакции; `53300` — исчерпаны подключения; `40001` — serialization failure; `40P01` — deadlock | Читать SQLSTATE из PGresult; завершить/откатить транзакцию; повторять по причине ошибки, не по общему правилу |
| PG cancel / statement timeout | Обычно `57014`; в явной транзакции требуется rollback/rollback to savepoint | Дождаться результата отменяемого запроса. Успех libpq Cancel означает успешную отправку запроса отмены, а не подтверждённое исполнение отмены или rollback |
| PG idle-in-transaction timeout | `25P03`, соединение завершается | Создать соединение и сессию заново; проверить, не был ли COMMIT уже отправлен |
| PG stop | Возможен `57P01`; аварийный обрыв может дать только EOF/transport error | Не требовать обязательного серверного SQLSTATE от оборванного транспорта |
| PgBouncer собственная ошибка | send_pooler_error использует `08P01`, если другой код не передан; текст `query_wait_timeout` сопровождается закрытием ожидающего клиента | Не трактовать этот код автоматически как ошибку SQL/протокола приложения; учитывать источник сообщения |
| Odyssey backend error | В изученной ветке frontend отправляет connection failure и закрывает прикреплённого клиента | Восстановить клиентскую сессию; исход отправленного COMMIT устанавливать отдельно |
| libpq transport | `PQstatus`, `PQresultStatus`, `PQerrorMessage`; PG_DIAG_SQLSTATE может отсутствовать | C libpq не генерирует исключение Python/Java; mapping ORM/драйвера другого языка в эту работу не входит |

[PG-CODES](sources.ru.md#pg-codes) [PG-ERROR](sources.ru.md#pg-error) [PG-CANCEL](sources.ru.md#pg-cancel) [PG-RESULT](sources.ru.md#pg-result) [PB-ERROR](sources.ru.md#pb-error) [PB-TIMEOUT](sources.ru.md#pb-timeout) [OD-FAIL](sources.ru.md#od-fail)

**Три окна COMMIT:** если до разрыва сервер достоверно не принял решение — старая транзакция не завершена; клиент без трассы этого обычно не знает. В sync wait commit уже локальный, но нужные ACK ещё не получены. После фиксации и потери ответа клиент не может вывести исход из EOF; автоматический повтор может дублировать бизнес-операцию. Допустимое действие — новый запрос проверки по бизнес-ключу/idempotency key и повтор целой операции по контракту приложения. Ни native PG, ни пулер не добавляют универсальный реестр исходов по client request ID. Истечение пользовательского deadline само по себе не отменяет серверную операцию.

**Проверка исхода не является универсальной гарантией exactly-once.** Идентификатор операции и результат должны фиксироваться атомарно с бизнес-изменением. В ASYNC отсутствие записи на новом primary не доказывает, что старый primary не исполнял операцию; внешние эффекты могли уже произойти. Отдельно требуется контракт для внешних действий и сроков хранения ключей. Пулер не добавляет такой реестр автоматически.

**Бюджет восстановления:** обнаружение → допустимость promotion → recovery/promotion → обновление маршрута → новый connect/auth → восстановление сессии. Очередь может добавить ещё одно ожидание. Эти этапы иногда перекрываются; сумма настроек не является доказанным временем восстановления. В libpq async connect/cancel общий deadline обеспечивает приложение. При двух пулерах очереди вложены: внешний backend может быть занят ожиданием внутреннего пула, хотя SQL ещё не исполняется на PG.
