# Источники и пределы доказательств

[English](sources.md) · [Реестр](README.ru.md)

**Метод:** статическое чтение кода и контрактов на 2026-12-22. Никакие сценарии, тесты, драйверы и кластеры не запускались. K — факт локального пути кода; D — документированный контракт; A — вывод о композиции при заданных условиях; O — открытый вопрос. K не означает формальное доказательство отказоустойчивости системы.

| Project | Ref | Commit |
| --- | --- | --- |
| postgres/postgres | `REL_18_7` | [f5c41f6681c910b3f69951bf6fb97c6d74605d25](https://github.com/postgres/postgres/tree/f5c41f6681c910b3f69951bf6fb97c6d74605d25) |
| patroni/patroni | `v5.0.0` | [b9178e7f15aca3b2d260ae6ad84adcf87aca13ec](https://github.com/patroni/patroni/tree/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec) |
| etcd-io/etcd | `v3.6.0` | [f5d605a93abe2fdfa13880aab0f1f3a4203628dd](https://github.com/etcd-io/etcd/tree/f5d605a93abe2fdfa13880aab0f1f3a4203628dd) |
| yandex/odyssey | `master; VERSION=1.7.0-rc1` | [1c1188e082ec0683ad5c1e78a136371f911df046](https://github.com/yandex/odyssey/tree/1c1188e082ec0683ad5c1e78a136371f911df046) |
| pgbouncer/pgbouncer | `pgbouncer_1_26_2` | [b346c7d623d50fd0e681ef4b9fded0da249a2d78](https://github.com/pgbouncer/pgbouncer/tree/b346c7d623d50fd0e681ef4b9fded0da249a2d78) |
| hashicorp/consul | `v1.22.0` | [7926532a57aad0a4286a78e0afecf2c11402240c](https://github.com/hashicorp/consul/tree/7926532a57aad0a4286a78e0afecf2c11402240c) |

Consul выбран как конкретизация варианта H. Изучены серверные endpoints session/KV и адаптер Patroni; совместная установка этих версий не проверена. Полнота анализа ограничена описанными путями и сценариями, а не всеми API продуктов.

<a id="pg-connect"></a>

## PG-CONNECT

**K:** Выбор host и проверка read-write при создании соединения. [src/interfaces/libpq/fe-connect.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L2958)

<a id="pg-reset"></a>

## PG-RESET

**K:** PQreset закрывает старое соединение и создаёт новое; прежняя серверная сессия не переносится. [src/interfaces/libpq/fe-connect.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-connect.c#L5321)

<a id="pg-commit"></a>

## PG-COMMIT

**K:** Ожидание синхронных реплик находится после локальной фиксации; транспортный обрыв не доказывает rollback. [src/backend/access/transam/xact.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xact.c#L1567)

<a id="pg-sync"></a>

## PG-SYNC

**K:** Отмена ожидания синхронной репликации не отменяет локальный commit; предупреждение отличается от SQL ERROR. [src/backend/replication/syncrep.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/syncrep.c#L289)

<a id="pg-wal"></a>

## PG-WAL

**K:** Штатный приём физического WAL; replay отстаёт от получения. [src/backend/replication/walreceiver.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/replication/walreceiver.c#L159)

<a id="pg-promote"></a>

## PG-PROMOTE

**K:** Promotion запускает выход standby из recovery; это не перенос клиентской сессии. [src/backend/access/transam/xlogrecovery.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/access/transam/xlogrecovery.c#L4503)

<a id="pg-snapshot"></a>

## PG-SNAPSHOT

**K:** Snapshot зависит от isolation mode: transaction-snapshot режим удерживает первый снимок, READ COMMITTED получает новый снимок для нового запроса. Replay не обновляет уже удерживаемый снимок. [src/backend/utils/time/snapmgr.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/time/snapmgr.c#L271)

<a id="pg-error"></a>

## PG-ERROR

**K:** SQL-ошибка в явной транзакции требует выхода из aborted-состояния; таймауты обрабатывает PG. [src/backend/tcop/postgres.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/tcop/postgres.c#L1134)

<a id="pg-cancel"></a>

## PG-CANCEL

**K:** Cancel использует отдельное соединение; доставка запроса отмены не определяет исход исходной операции. [src/interfaces/libpq/fe-cancel.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-cancel.c#L68)

<a id="pg-result"></a>

## PG-RESULT

**K:** Серверный SQLSTATE читается из PGresult; локальная транспортная ошибка не обязана содержать его. [src/interfaces/libpq/fe-exec.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/interfaces/libpq/fe-exec.c#L3497)

<a id="pg-codes"></a>

## PG-CODES

**K:** Имена и коды ошибок берутся из errcodes.txt, а не угадываются по тексту исключения. [src/backend/utils/errcodes.txt](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/errcodes.txt#L257)

<a id="pg-listen"></a>

## PG-LISTEN

**K:** Регистрация LISTEN относится к PG-сессии; уведомления не являются восстановимой клиентской очередью. [src/backend/commands/async.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/async.c#L737)

<a id="pg-lock"></a>

## PG-LOCK

**K:** Session advisory lock и transaction advisory lock имеют разные сроки жизни. [src/backend/utils/adt/lockfuncs.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/utils/adt/lockfuncs.c#L632)

<a id="pg-cursor"></a>

## PG-CURSOR

**K:** Курсор/portal принадлежит backend; WITH HOLD не превращает его в переносимый объект. [src/backend/commands/portalcmds.c](https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/src/backend/commands/portalcmds.c#L45)

<a id="pb-auth"></a>

## PB-AUTH

**K:** Frontend-аутентификация выполняется самим пулером; она не является сквозной PG-сессией. [src/client.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/client.c#L444)

<a id="pb-tls"></a>

## PB-TLS

**D:** Клиентский TLS и TLS к backend имеют отдельные настройки и проверки; TLS завершается на пулере. [doc/config.md](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/doc/config.md#L894)

<a id="od-auth"></a>

## OD-AUTH

**K:** Способ frontend-аутентификации задаётся правилом Odyssey; storage-соединение настраивается отдельно. [sources/rules.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/rules.c#L2344)

<a id="pat-dcs"></a>

## PAT-DCS

**K:** Без пригодной конфигурации DCS Patroni не создаёт рабочую HA-конфигурацию. [patroni/dcs/__init__.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/__init__.py#L113)

<a id="pat-raft-dcs"></a>

## PAT-RAFT-DCS

**K:** У Patroni есть Raft DCS adapter: отсутствие внешнего etcd не означает отсутствие любого DCS. Этот backend не выбран для подробных досье. [patroni/dcs/raft.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/raft.py#L345)

<a id="pat-raft-status"></a>

## PAT-RAFT-STATUS

**D:** В закреплённой документации встроенный Raft DCS отмечен deprecated. Альтернативный DCS в досье H конкретизирован как Consul; это выбор охвата, а не утверждение невозможности Raft DCS. [docs/yaml_configuration.rst](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/docs/yaml_configuration.rst#L207)

<a id="pat-role"></a>

## PAT-ROLE

**K:** Promotion выполняется после координации и проверок кандидата; механизм не переносит SQL-сессию. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1324)

<a id="pat-candidate"></a>

## PAT-CANDIDATE

**K:** Пригодность кандидата зависит от lag, timeline и статусов peers; лимит lag относительно последней опубликованной позиции не даёт абсолютного RPO. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1530)

<a id="pat-switch"></a>

## PAT-SWITCH

**K:** Плановое переключение вызывает demote(graceful); в mode_control это fast stop с checkpoint, а не ожидание конца всех пользовательских транзакций. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2082)

<a id="pat-peer"></a>

## PAT-PEER

**K:** Выборы используют REST-статусы других Patroni-агентов; доступность DCS не заменяет эти связи. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1406)

<a id="pat-demo"></a>

## PAT-DEMO

**K:** Demotion останавливает PG и организует следование новой истории; действующие соединения не сохраняются. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1904)

<a id="pat-failsafe"></a>

## PAT-FAILSAFE

**K:** Failsafe продолжает существующее лидерство только при подтверждении всех участников сохранённой топологии. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L1468)

<a id="pat-dcserror"></a>

## PAT-DCSError

**K:** DCS-ошибка влияет на write availability; paused/failsafe имеют отдельные ветки. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L2760)

<a id="pat-rejoin"></a>

## PAT-REJOIN

**K:** Возврат старого primary зависит от rewind/reinitialize и конфигурации; обычный restart не объединяет истории. [patroni/ha.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/ha.py#L693)

<a id="pat-etcd"></a>

## PAT-ETCD

**K:** Право primary координируется через условную запись leader key с lease. [patroni/dcs/etcd3.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/etcd3.py#L935)

<a id="pat-consul"></a>

## PAT-CONSUL

**K:** Consul session создаётся с behavior=delete и lock_delay=0.001; это не стандартный lock-delay 15s. [patroni/dcs/consul.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/consul.py#L342)

<a id="pat-consul-lock"></a>

## PAT-CONSUL-LOCK

**K:** Consul backend использует acquire=session для leader key; не управляет маршрутом SQL автоматически. [patroni/dcs/consul.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/dcs/consul.py#L596)

<a id="pat-api"></a>

## PAT-API

**K:** /primary использует локальное HA-состояние; HTTP 200 не является новой проверкой кворума и готовности SQL. [patroni/api.py](https://github.com/patroni/patroni/blob/b9178e7f15aca3b2d260ae6ad84adcf87aca13ec/patroni/api.py#L354)

<a id="etcd-kv"></a>

## ETCD-KV

**K:** Raft согласует данные etcd, а не WAL PostgreSQL. [server/etcdserver/v3_server.go](https://github.com/etcd-io/etcd/blob/f5d605a93abe2fdfa13880aab0f1f3a4203628dd/server/etcdserver/v3_server.go#L144)

<a id="consul-kv"></a>

## CONSUL-KV

**K:** Consul передаёт изменения KV/lock в собственный Raft; это управляющая история. [agent/consul/kvs_endpoint.go](https://github.com/hashicorp/consul/blob/7926532a57aad0a4286a78e0afecf2c11402240c/agent/consul/kvs_endpoint.go#L103)

<a id="consul-session"></a>

## CONSUL-SESSION

**K:** Изменения Consul session согласуются серверной системой; сроки зависят от обнаружения и истечения session. [agent/consul/session_endpoint.go](https://github.com/hashicorp/consul/blob/7926532a57aad0a4286a78e0afecf2c11402240c/agent/consul/session_endpoint.go#L50)

<a id="od-tsa"></a>

## OD-TSA

**K:** TSA использует кешируемый результат pg_is_in_recovery; при mismatch attach пробует другой endpoint. [sources/backend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1043)

<a id="od-attach"></a>

## OD-ATTACH

**K:** Привязка клиента к backend проходит attach/connect/startup/deploy; очередь ограничена pool timeout. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L584)

<a id="od-detach"></a>

## OD-DETACH

**K:** Detach зависит от режима пула и состояния транзакции; transaction pooling не равно session pooling. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L1798)

<a id="od-guc"></a>

## OD-GUC

**K:** maintain_params восстанавливает отслеживаемые параметры при attach, но не весь произвольный backend state. [sources/deploy.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/deploy.c#L36)

<a id="od-vars"></a>

## OD-VARS

**K:** Перечень отслеживаемых параметров конечен; наличие enum не доказывает обработку любого SET ROLE. [sources/include/kiwi/var.h](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/include/kiwi/var.h#L22)

<a id="od-prep"></a>

## OD-PREP

**K:** Протокольные prepared statements/portals имеют отдельные кеши; DISCARD инвалидирует их. [sources/xplan.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/xplan.c#L1765)

<a id="od-prep-sql"></a>

## OD-PREP-SQL

**K:** Виртуальная обработка служебных prepared names не означает виртуализации произвольного SQL PREPARE. [sources/virtual.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/virtual.c#L658)

<a id="od-listen"></a>

## OD-LISTEN

**K:** pool_pin_on_listen включает отдельную обработку удержания backend после LISTEN. [sources/stream.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/stream.c#L305)

<a id="od-fail"></a>

## OD-FAIL

**K:** Read/write-ошибка прикреплённого backend имеет путь закрытия клиента и backend. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L3557)

<a id="od-cancel"></a>

## OD-CANCEL

**K:** Cancel пересылается к конкретному backend и остаётся best effort; это не rollback-подтверждение. [sources/backend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/backend.c#L1118)

<a id="od-route"></a>

## OD-ROUTE

**K:** Автомаршрутизация SELECT — отдельная опция RC-снимка, не свойство обычного TSA. [sources/frontend.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/frontend.c#L965)

<a id="od-config"></a>

## OD-CONFIG

**K:** Backend connect timeout и клиентские/пуловые ожидания — разные таймеры. [sources/config.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/config.c#L106)

<a id="pb-host"></a>

## PB-HOST

**K:** Список host управляет новыми попытками подключения; проверки роли primary здесь нет. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1691)

<a id="pb-retry"></a>

## PB-RETRY

**K:** server_login_retry ограничивает повторные попытки после ошибки establishment. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1877)

<a id="pb-pool"></a>

## PB-POOL

**K:** ReadyForQuery и pooling mode определяют возможность освобождения backend. [src/server.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/server.c#L155)

<a id="pb-guc"></a>

## PB-GUC

**K:** В 1.26.2 отслеживаются, в частности, search_path и default_transaction_read_only; PG должен их сообщать. [src/varcache.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/varcache.c#L96)

<a id="pb-prep"></a>

## PB-PREP

**K:** Протокольные Parse/Bind имеют виртуализацию имён и re-prepare; SQL PREPARE — другая функция. [src/prepare.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/prepare.c#L310)

<a id="pb-fail"></a>

## PB-FAIL

**K:** Отключение активного backend разрывает связанного клиента. [src/objects.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/objects.c#L1324)

<a id="pb-error"></a>

## PB-ERROR

**K:** В части ошибок PgBouncer использует 08P01 как значение по умолчанию; это не доказательство ошибки SQL клиента. [src/proto.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/proto.c#L260)

<a id="pb-timeout"></a>

## PB-TIMEOUT

**K:** Истечение query_wait_timeout закрывает ожидающего клиента; queue timeout не равен server statement timeout. [src/janitor.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/janitor.c#L349)

<a id="pb-reload"></a>

## PB-RELOAD

**K:** Смена host при reload помечает серверные соединения для закрытия; существующая сессия не переносится. [src/loader.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/loader.c#L419)

<a id="pb-fast"></a>

## PB-FAST

**K:** server_fast_close влияет на session pooling: старое назначение закрывается раньше с разрывом клиента. [src/janitor.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/janitor.c#L509)

<a id="pb-cancel"></a>

## PB-CANCEL

**K:** Upstream-тесты описывают пересылку cancel; тест прочитан, но не выполнен. [test/test_cancel.py](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/test/test_cancel.py#L8)

<a id="pb-restart"></a>

## PB-RESTART

**K:** WAIT_FOR_CLIENTS — отдельный shutdown mode, а не перенос клиентской сессии в другой процесс. [src/admin.c](https://github.com/pgbouncer/pgbouncer/blob/b346c7d623d50fd0e681ef4b9fded0da249a2d78/src/admin.c#L953)

<a id="od-restart"></a>

## OD-RESTART

**K:** Online-restart connection dropping включён по умолчанию в изученном RC; graceful не равен сохранению всех клиентов. [sources/config.c](https://github.com/yandex/odyssey/blob/1c1188e082ec0683ad5c1e78a136371f911df046/sources/config.c#L55)

## Документация для дополнительной сверки

- [libpq connection/reset](https://www.postgresql.org/docs/18/libpq-connect.html)
- [libpq status](https://www.postgresql.org/docs/18/libpq-status.html)
- [libpq cancel](https://www.postgresql.org/docs/18/libpq-cancel.html)
- [PG session defaults](https://www.postgresql.org/docs/18/runtime-config-client.html)
- [LISTEN](https://www.postgresql.org/docs/18/sql-listen.html)
- [PG failover](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [Patroni replication modes](https://patroni.github.io/latest/replication_modes.html)
- [Patroni failsafe](https://patroni.github.io/latest/dcs_failsafe_mode.html)
- [PgBouncer features](https://www.pgbouncer.org/features.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [PgBouncer administration](https://www.pgbouncer.org/usage.html)
- [Odyssey rules](https://pg-odyssey.tech/configuration/rules.html)
- [Odyssey pooling](https://pg-odyssey.tech/features/pooling.html)
- [Consul sessions](https://developer.hashicorp.com/consul/docs/automate/session)
- [Consul session API](https://developer.hashicorp.com/consul/api-docs/session)

Документация пулеров содержит упрощения: общий запрет SET в transaction pooling не описывает новые tracked GUC; две заявленные pooling-модели Odyssey не исчерпывают parser этой RC-ревизии. В спорных случаях вывод ниже привязан к коду и настройкам; не распространяем свойства RC на stable-релизы.
