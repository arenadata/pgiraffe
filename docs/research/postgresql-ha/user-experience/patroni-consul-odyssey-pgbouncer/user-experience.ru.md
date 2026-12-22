# H4: PG + Patroni + Consul — Odyssey → PgBouncer → PG

[English](user-experience.md) · [Реестр](../README.ru.md)

**Краткий вывод.** libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. Система может автоматически менять primary, но восстановление маршрута зависит от выбранного клиентского слоя. S сохраняет привычный SQL/session context до потери конечного backend; failover не переносит открытую Tx. Приложение отвечает за reconnect, session setup и проверку неопределённого COMMIT.

**Статус:** статический архитектурный разбор. Механизмы подтверждены кодом/документацией; цепочки и наблюдаемые клиентом исходы — условный вывод A, а не запущенный стенд. Не приписываем ASYNC гарантию сохранения всех ACK.

## 1. Зафиксированная конфигурация

| Параметр | Значение |
| --- | --- |
| PG / driver | PostgreSQL + libpq 18.7 (`f5c41f6681c910b3f69951bf6fb97c6d74605d25`); PG x3: primary + standby x2 |
| Controller | Три Patroni 5.0.0 + три Consul server 1.22.0 и локальные client agents; Patroni использует Consul session/KV acquire, consistency=consistent. |
| Client path | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. |
| Pool mode | S/S baseline; T и P ограничения отдельно в матрице совместимости. |
| Durability | ASYNC baseline; SYNC/strict/remote_apply варианты отдельно |
| Versions | Odyssey `1c1188e082ec0683ad5c1e78a136371f911df046` (RC) PgBouncer 1.26.2 `b346c7d623d50fd0e681ef4b9fded0da249a2d78`; все SHA — в источниках |
| Budgets / auth / isolation | [Общие настройки](../settings.ru.md) |
| Endpoint HA | Единственный вход каждого используемого типа в базе; отдельный frontend failover не подразумевается. |

Три экземпляра DCS не равны трём участникам подтверждения WAL. Рисунок показывает роли до отказа и направления данных, а не гарантию неизменного primary.

```mermaid
flowchart LR
    A["Приложение / libpq"]
    A --> O["Odyssey RW / TSA"]
    O --> B["PgBouncer per PG / fixed host / S"]
    B --> P["PG primary"]
    P -->|"WAL"| R["PG standby x2"]
    C["Patroni agents x3"] -.-> P
    C -.-> R
    C <-.-> CA["Consul client agents x3"]
    CA <-.-> D["Consul servers x3"]
```

## 2. Штатный пользовательский путь

1. Приложение выбирает endpoint и открывает libpq соединение по пути выше; TCP/TLS/auth проверяются на каждом используемом участке.

2. После допуска на primary выполняется session setup. В S конечный backend закреплён до release/ошибки; в T нужно применять контракт конкретного состояния.

3. Запросы и BEGIN/COMMIT выполняет PG. Ответ проходит назад через те же звенья. DCS не выполняет SQL и не подтверждает WAL.

4. Приложение читает финальный PGresult; при SQL ERROR завершает aborted Tx. При backend loss переходит к отдельному reconnect/outcome контракту.

[PG-CONNECT](../sources.ru.md#pg-connect) [PG-COMMIT](../sources.ru.md#pg-commit) [OD-ATTACH](../sources.ru.md#od-attach) [OD-AUTH](../sources.ru.md#od-auth) [PB-POOL](../sources.ru.md#pb-pool) [PB-AUTH](../sources.ru.md#pb-auth)

## 3. Полная применимость сценариев

Каждая строка подставляет локальную модель в [девять полей каталога](../scenario-catalog.ru.md). Исходные параметры — §1, состояние сессии — [матрица совместимости](../session-compatibility.ru.md), SQLSTATE/deadlines — [общий контракт](../settings.ru.md). A — вывод из K/D механизмов; V — отдельно выбранный режим/маршрут; N — неприменимо с указанной причиной; O — неполная доказательная граница. Ни один статус не означает runtime validation.

| ID / статус | Механизм и наблюдаемый исход в этой конфигурации | Действие приложения / отличие от single PG | Основание |
| --- | --- | --- | --- |
| [U01](../scenario-catalog.ru.md#u01) **A/O** | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. Один и тот же app user на PG; forced-user mapping не включён. Frontend login и создание/reuse PG backend — разные этапы: первый SQL может обнаружить downstream auth/connect failure после успешного входа в пулер. | Проверить PQstatus/PQerrorMessage; разделять проблему входа в пулер и подключения пулера к PG. | [PG-CONNECT](../sources.ru.md#pg-connect) [OD-ATTACH](../sources.ru.md#od-attach) [PB-RETRY](../sources.ru.md#pb-retry) |
| [U02](../scenario-catalog.ru.md#u02) **A** | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. | Использовать правильный selector; при reconnect заново пройти admission, затем восстановить сессию. | [PG-CONNECT](../sources.ru.md#pg-connect) [OD-TSA](../sources.ru.md#od-tsa) [PB-HOST](../sources.ru.md#pb-host) [PAT-ROLE](../sources.ru.md#pat-role) |
| [U03](../scenario-catalog.ru.md#u03) **A** | Две очереди: внешний backend может быть занят ожиданием внутреннего. Лимиты 20 на каждом звене не означают 20 глобально доступных PG sessions. | Вести отдельный acquisition deadline и ограниченный retry/backoff; не считать очередь временем исполнения SQL. | [OD-ATTACH](../sources.ru.md#od-attach) [PB-TIMEOUT](../sources.ru.md#pb-timeout) [PB-POOL](../sources.ru.md#pb-pool) |
| [U04](../scenario-catalog.ru.md#u04) **A** | В базовом S SQL исполняет конечный PG. При T следующая autocommit операция может получить другой backend; routing не является replay SQL. | Читать финальный PGresult, не повторять write только из-за неполного ответа. | [PG-RESULT](../sources.ru.md#pg-result) [PB-POOL](../sources.ru.md#pb-pool) [OD-DETACH](../sources.ru.md#od-detach) |
| [U05](../scenario-catalog.ru.md#u05) **A** | Для выбранного S/S BEGIN→операторы→COMMIT/ROLLBACK остаются на одном конечном backend. T сохраняет transaction affinity, но не cross-Tx session identity. | Закончить Tx явно; после обрыва не продолжать её на новом соединении с середины. | [PB-POOL](../sources.ru.md#pb-pool) [OD-DETACH](../sources.ru.md#od-detach) [PG-COMMIT](../sources.ru.md#pg-commit) |
| [U06](../scenario-catalog.ru.md#u06) **A** | SQL ERROR конечного PG оставляет явную Tx aborted; 25P02 не требует автоматически менять primary. Отличать от ошибки самого пулера. | Обработать исходную причину, очистить Tx state. Для serialization failure/deadlock повторять целую Tx по bounded retry policy, не только последний SQL. | [PG-ERROR](../sources.ru.md#pg-error) [PG-CODES](../sources.ru.md#pg-codes) [PB-POOL](../sources.ru.md#pb-pool) [OD-DETACH](../sources.ru.md#od-detach) |
| [U07](../scenario-catalog.ru.md#u07) **A/O** | Cancel должен пройти два proxy mapping; полная interoperability этой пары не проверена. PG statement_timeout остаётся на конечном backend; успех отправки не доказывает отмену write. | Дождаться результата исходного запроса; не использовать успех отправки Cancel как доказательство отсутствия write. | [PG-CANCEL](../sources.ru.md#pg-cancel) [PG-ERROR](../sources.ru.md#pg-error) [OD-CANCEL](../sources.ru.md#od-cancel) [PB-CANCEL](../sources.ru.md#pb-cancel) |
| [U08](../scenario-catalog.ru.md#u08) **A/O** | Поток закреплён за исходным backend; при его потере client stream не продолжается на standby. Заняты ресурсы обоих пулов. | Проверить завершение, ограничить время владения backend; для возобновления нужен прикладной checkpoint/dedup. | [PG-RESULT](../sources.ru.md#pg-result) [PB-POOL](../sources.ru.md#pb-pool) [OD-DETACH](../sources.ru.md#od-detach) |
| [U09](../scenario-catalog.ru.md#u09) **A** | Открытая Tx удерживает конечный backend; PG timeout 60s относится к idle-in-transaction. В цепочке удерживаются несколько соединений. | Сократить Tx, правильно обрабатывать abort/disconnect, отделять lock wait от pool acquisition. | [PG-ERROR](../sources.ru.md#pg-error) [OD-DETACH](../sources.ru.md#od-detach) [PB-TIMEOUT](../sources.ru.md#pb-timeout) |
| [U10](../scenario-catalog.ru.md#u10) **A/O** | Tracked GUC отдельно от произвольного SET ROLE. В S/S привязка сохраняется, пока жив конечный backend. В T действует подробная матрица совместимости; любой T в цепочке разрушает общее обещание session affinity. | Выбрать совместимый режим; после reconnect пересоздать ресурсы, а не продолжать старый backend context. | [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) [OD-PREP](../sources.ru.md#od-prep) [PB-PREP](../sources.ru.md#pb-prep) [PG-LISTEN](../sources.ru.md#pg-listen) [PG-LOCK](../sources.ru.md#pg-lock) [PG-CURSOR](../sources.ru.md#pg-cursor) |
| [U11](../scenario-catalog.ru.md#u11) **A/O** | Протокольные Parse/Bind отдельно от SQL PREPARE. В S/S привязка сохраняется, пока жив конечный backend. В T действует подробная матрица совместимости; любой T в цепочке разрушает общее обещание session affinity. | Выбрать совместимый режим; после reconnect пересоздать ресурсы, а не продолжать старый backend context. | [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) [OD-PREP](../sources.ru.md#od-prep) [PB-PREP](../sources.ru.md#pb-prep) [PG-LISTEN](../sources.ru.md#pg-listen) [PG-LOCK](../sources.ru.md#pg-lock) [PG-CURSOR](../sources.ru.md#pg-cursor) |
| [U12](../scenario-catalog.ru.md#u12) **V/A** | Tx-local temp/cursor отдельно от состояния после commit. В S/S привязка сохраняется, пока жив конечный backend. В T действует подробная матрица совместимости; любой T в цепочке разрушает общее обещание session affinity. | Выбрать совместимый режим; после reconnect пересоздать ресурсы, а не продолжать старый backend context. | [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) [OD-PREP](../sources.ru.md#od-prep) [PB-PREP](../sources.ru.md#pb-prep) [PG-LISTEN](../sources.ru.md#pg-listen) [PG-LOCK](../sources.ru.md#pg-lock) [PG-CURSOR](../sources.ru.md#pg-cursor) |
| [U13](../scenario-catalog.ru.md#u13) **V/A** | LISTEN и session lock отдельно от NOTIFY и transaction lock. В S/S привязка сохраняется, пока жив конечный backend. В T действует подробная матрица совместимости; любой T в цепочке разрушает общее обещание session affinity. | Выбрать совместимый режим; после reconnect пересоздать ресурсы, а не продолжать старый backend context. | [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) [OD-PREP](../sources.ru.md#od-prep) [PB-PREP](../sources.ru.md#pb-prep) [PG-LISTEN](../sources.ru.md#pg-listen) [PG-LOCK](../sources.ru.md#pg-lock) [PG-CURSOR](../sources.ru.md#pg-cursor) |
| [U14](../scenario-catalog.ru.md#u14) **V/A** | Базовый endpoint только RW/primary. RO — отдельный маршрут: Odyssey read-only/prefer-standby, а B-ветка при её наличии фиксируется отдельно. Ни роль, ни успешный SELECT не доказывают read-your-writes. | Критичные после-write чтения отправлять на primary или использовать явный LSN/causal contract. | [PG-WAL](../sources.ru.md#pg-wal) [PG-SYNC](../sources.ru.md#pg-sync) [PG-SNAPSHOT](../sources.ru.md#pg-snapshot) [OD-TSA](../sources.ru.md#od-tsa) [PB-HOST](../sources.ru.md#pb-host) |
| [F01](../scenario-catalog.ru.md#f01) **A** | Patroni должен получить/подтвердить authority, выбрать допустимую standby и завершить promotion; DCS quorum сам по себе не завершает этот путь. TSA выбирает pb endpoint соответствующего PG; fixed-host внутренних B не требует перестановки hosts. Новый final PG требует нового конечного backend. | Reconnect, восстановление session state, определение исходов и повтор whole operation по контракту. | [PAT-ROLE](../sources.ru.md#pat-role) [PAT-DEMO](../sources.ru.md#pat-demo) [PG-RESET](../sources.ru.md#pg-reset) [PG-COMMIT](../sources.ru.md#pg-commit) [OD-FAIL](../sources.ru.md#od-fail) [PB-FAIL](../sources.ru.md#pb-fail) [PAT-CANDIDATE](../sources.ru.md#pat-candidate) |
| [F02](../scenario-catalog.ru.md#f02) **A** | Patroni должен получить/подтвердить authority, выбрать допустимую standby и завершить promotion; DCS quorum сам по себе не завершает этот путь. TSA выбирает pb endpoint соответствующего PG; fixed-host внутренних B не требует перестановки hosts. Новый final PG требует нового конечного backend. В Patroni graceful demotion использует fast stop с checkpoint: активные сессии закрываются, незавершённые Tx не продолжаются. Предварительный drain требует отдельной процедуры. | Подготовить reconnect и повтор session setup; не предполагать сохранение long-running Tx. | [PAT-DEMO](../sources.ru.md#pat-demo) [PAT-SWITCH](../sources.ru.md#pat-switch) [PAT-ROLE](../sources.ru.md#pat-role) [PG-PROMOTE](../sources.ru.md#pg-promote) [PG-RESET](../sources.ru.md#pg-reset) [PB-RELOAD](../sources.ru.md#pb-reload) [PB-FAST](../sources.ru.md#pb-fast) |
| [F03](../scenario-catalog.ru.md#f03) **V/A** | ASYNC RW может продолжаться при потере одной standby. В SYNC strict ACK ждёт пригодную sync-копию; RO-клиенты потерянной реплики переподключаются. | Отличать primary loss от sync stall; контролировать deadline и исход sent COMMIT. | [PG-SYNC](../sources.ru.md#pg-sync) [PAT-ROLE](../sources.ru.md#pat-role) [PG-WAL](../sources.ru.md#pg-wal) [PAT-CANDIDATE](../sources.ru.md#pat-candidate) |
| [F04](../scenario-catalog.ru.md#f04) **A** | Отказ любого используемого звена блокирует путь; отказ inner может проявиться как backend failure внешнего. Нет второго автоматического entry endpoint. | Reconnect после восстановления либо через заранее настроенный альтернативный вход; исходы проверять отдельно. | [PG-RESET](../sources.ru.md#pg-reset) [OD-FAIL](../sources.ru.md#od-fail) [PB-FAIL](../sources.ru.md#pb-fail) |
| [F05](../scenario-catalog.ru.md#f05) **A/O** | PgBouncer RELOAD не переносит session; WAIT_FOR_CLIENTS ждёт завершения клиентов, rolling требует нескольких экземпляров. Odyssey online restart запускает нового приёмщика; drop_enabled по умолчанию закрывает старые соединения между Tx. Порядок обновления двух продуктов и compatibility handoff не проверены. | Обрабатывать возможный reconnect; учитывать drain в deadline; не обещать zero interruption без конкретной процедуры. | [PB-RELOAD](../sources.ru.md#pb-reload) [PB-FAST](../sources.ru.md#pb-fast) [OD-FAIL](../sources.ru.md#od-fail) [PB-RESTART](../sources.ru.md#pb-restart) [OD-RESTART](../sources.ru.md#od-restart) |
| [F06](../scenario-catalog.ru.md#f06) **A** | Один PG может отвечать при недоступном агенте; новый role transition зависит от authority/peers. При watchdog=off в базе не заявляем жёсткое fencing при зависании агента. | Не инициировать запись на произвольном доступном PG только из-за ошибки controller endpoint. | [PAT-ROLE](../sources.ru.md#pat-role) [PAT-DEMO](../sources.ru.md#pat-demo) [PAT-DCSError](../sources.ru.md#pat-dcserror) [PAT-PEER](../sources.ru.md#pat-peer) |
| [F07](../scenario-catalog.ru.md#f07) **A** | consul — используемый DCS; при недоступности authority базовый Patroni демонтирует primary. Failsafe=true — отдельная all-peers ветка, не автоматический новый лидер. | Reconnect/retry по deadline и контракту исходов; не путать read-only деградацию с сохранением старой PG-сессии. | [PAT-DCSError](../sources.ru.md#pat-dcserror) [PAT-FAILSAFE](../sources.ru.md#pat-failsafe) [PAT-DEMO](../sources.ru.md#pat-demo) [CONSUL-KV](../sources.ru.md#consul-kv) |
| [F08](../scenario-catalog.ru.md#f08) **A** | Первый hop: к внешнему пулеру. При обрыве нельзя определить исход sent COMMIT; новый connect заново создаёт session. | Определить outcome для write/COMMIT; восстановить только необходимое session state и повторять безопасно. | [PG-RESET](../sources.ru.md#pg-reset) [PG-RESULT](../sources.ru.md#pg-result) [PG-COMMIT](../sources.ru.md#pg-commit) |
| [F09](../scenario-catalog.ru.md#f09) **A** | Живой frontend не сохраняет downstream Tx. При inter-proxy разрыве каждый внешний клиент, связанный с потерянным inner socket, может получить disconnect; независимые sockets не обязаны закрыться. | Обрабатывать ошибку верхнего звена и outcome, а не считать подключение к proxy сохранённой PG-сессией. | [OD-FAIL](../sources.ru.md#od-fail) [PB-FAIL](../sources.ru.md#pb-fail) [PG-COMMIT](../sources.ru.md#pg-commit) |
| [F10](../scenario-catalog.ru.md#f10) **A** | PG→PG WAL/ACK нарушен независимо от выбранного client endpoint. ASYNC, SYNC и remote_apply различаются по settings, а не по наличию Odyssey → PgBouncer → PG. | Выбирать явно допустимый consistency/availability trade-off; следить за read-after-write маршрутами. | [PG-WAL](../sources.ru.md#pg-wal) [PG-SYNC](../sources.ru.md#pg-sync) [PAT-ROLE](../sources.ru.md#pat-role) |
| [F11](../scenario-catalog.ru.md#f11) **A** | Связь Patroni→consul через локальный Consul agent. Не является SQL-путём, но участвует в возможности сохранить/назначить primary. Не каждое нарушение немедленно закрывает клиентский socket. | Использовать нормальный route/role contract; не обходить controller при поиске writable node. | [PAT-CONSUL-LOCK](../sources.ru.md#pat-consul-lock) [PAT-DCSError](../sources.ru.md#pat-dcserror) |
| [F12](../scenario-catalog.ru.md#f12) **A** | REST между Patroni peers. Не является SQL-путём, но участвует в возможности сохранить/назначить primary. Не каждое нарушение немедленно закрывает клиентский socket. | Применять общий deadline и различать отсутствие primary от ошибки подключения к самому пулеру. | [PAT-PEER](../sources.ru.md#pat-peer) [PAT-FAILSAFE](../sources.ru.md#pat-failsafe) [PAT-ROLE](../sources.ru.md#pat-role) [PAT-CANDIDATE](../sources.ru.md#pat-candidate) |
| [F13](../scenario-catalog.ru.md#f13) **A** | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. TSA cache, DNS update и освобождение старого backend не атомарны. Для M-route добавляется человеческая задержка; для цепочки есть состояние каждого proxy. | Учитывать propagation budget, повторять connect с ограничением и не повторять неясный write без проверки. | [OD-TSA](../sources.ru.md#od-tsa) [PB-HOST](../sources.ru.md#pb-host) [PB-RELOAD](../sources.ru.md#pb-reload) [PB-FAST](../sources.ru.md#pb-fast) [PAT-API](../sources.ru.md#pat-api) [PG-CONNECT](../sources.ru.md#pg-connect) |
| [F14](../scenario-catalog.ru.md#f14) **A** | Patroni проверяет divergent history и выбирает rewind/reinitialize/follow. Старые fixed-host B остаются локальными: outer TSA должен отфильтровать теперь-standby. | Не подключаться к старому PG только потому, что его TCP снова отвечает; проверять outcome в выбранной истории. | [PAT-REJOIN](../sources.ru.md#pat-rejoin) [PAT-DEMO](../sources.ru.md#pat-demo) [PG-WAL](../sources.ru.md#pg-wal) |
| [F15](../scenario-catalog.ru.md#f15) **A** | Ограничения db/user/endpoint не равны глобальному admission control PG. Два лимита создают вложенные очереди и удержание outer sockets. | Ограничить число запросов/повторов, собирать причину и стадию ожидания; избегать бесконечного retry storm. | [OD-ATTACH](../sources.ru.md#od-attach) [PB-TIMEOUT](../sources.ru.md#pb-timeout) [PB-RETRY](../sources.ru.md#pb-retry) [PG-CODES](../sources.ru.md#pg-codes) |
| [C01](../scenario-catalog.ru.md#c01) **A** | Если PG достоверно ещё не принял решение COMMIT, локальной фиксации нет; незавершённая Tx не переносится на новый backend. Но клиент, видящий только EOF/timeout, обычно не может доказать, что разрыв попал именно в это окно. | Применить outcome check/idempotency; не переносить незавершённую Tx на новый socket. | [PG-COMMIT](../sources.ru.md#pg-commit) [PG-RESET](../sources.ru.md#pg-reset) [PG-RESULT](../sources.ru.md#pg-result) |
| [C02](../scenario-catalog.ru.md#c02) **V/A** | Применимо к SYNC-варианту всех этих PG. Уже local commit; ожидание ACK/отмена ожидания происходят внутри PG. Два proxy deadline не являются дополнительными durability барьерами. | Не повторять write как заведомо rejected; различать local status, cluster policy и клиентский ACK. | [PG-COMMIT](../sources.ru.md#pg-commit) [PG-SYNC](../sources.ru.md#pg-sync) |
| [C03](../scenario-catalog.ru.md#c03) **A** | В этом окне PG уже зафиксировал Tx, но ответ потерян на одном из SQL hop. EOF не означает rollback; в ASYNC выбранная после promotion история дополнительно может не содержать старый local commit. | Проверить бизнес-ключ/результат на актуальном primary; при повторе использовать idempotent application contract. | [PG-COMMIT](../sources.ru.md#pg-commit) [PG-RESULT](../sources.ru.md#pg-result) [PAT-ROLE](../sources.ru.md#pat-role) |
| [C04](../scenario-catalog.ru.md#c04) **V/A** | Применимо к SYNC-варианту всех этих PG. Уже local commit; ожидание ACK/отмена ожидания происходят внутри PG. Два proxy deadline не являются дополнительными durability барьерами. QueryCancelPending отменяет только ожидание sync ACK: PG выдаёт WARNING, не undo; надо прочитать warning и финальный результат COMMIT. | Не классифицировать любой cancel как отсутствие write; учитывать предупреждения и фактическую политику ACK. | [PG-SYNC](../sources.ru.md#pg-sync) [PG-CANCEL](../sources.ru.md#pg-cancel) |
| [C05](../scenario-catalog.ru.md#c05) **A** | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. PQreset создаёт новую session; cached GUC/plan support не восстанавливает старую Tx, temp tables, locks и потерянный ответ. | Отдельно выполнить reconnect, session restore, outcome lookup и bounded whole-operation retry. | [PG-RESET](../sources.ru.md#pg-reset) [PG-CONNECT](../sources.ru.md#pg-connect) [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) |
| [X01](../scenario-catalog.ru.md#x01) **O** | Изучены отдельные механизмы consul/Patroni/PG, но не все взаимные interleavings. Нельзя вывести общий safe/unsafe verdict из одного lease или SQL результата. | Следовать каждому независимому контракту; при неизвестном outcome не выполнять blind replay. | [PAT-DCSError](../sources.ru.md#pat-dcserror) [PAT-FAILSAFE](../sources.ru.md#pat-failsafe) [PG-SYNC](../sources.ru.md#pg-sync) [PAT-API](../sources.ru.md#pat-api) |
| [X02](../scenario-catalog.ru.md#x02) **A/O** | S/S affinity выводится из двух закреплений. В T-композициях нужны все условия матрицы; end-to-end Cancel/startup и prepared invalidation этой пары не проверены выполнением. | Не менять endpoint посреди Tx; проверять outcome, совместимость параметров и отдельный Cancel-path. | [OD-ATTACH](../sources.ru.md#od-attach) [OD-CANCEL](../sources.ru.md#od-cancel) [PB-CANCEL](../sources.ru.md#pb-cancel) [OD-GUC](../sources.ru.md#od-guc) [PB-GUC](../sources.ru.md#pb-guc) [PB-RELOAD](../sources.ru.md#pb-reload) |

## 4. Последовательность переключения

Patroni должен получить/подтвердить authority, выбрать допустимую standby и завершить promotion; DCS quorum сам по себе не завершает этот путь. TSA выбирает pb endpoint соответствующего PG; fixed-host внутренних B не требует перестановки hosts. Новый final PG требует нового конечного backend.

Далее приложение должно различить: (1) новый endpoint доступен; (2) создана новая PG-сессия; (3) восстановлены нужные session resources; (4) установлены исходы прежних writes. Ни один этап не доказывает следующий. Открытая Tx не продолжается с последнего оператора на другом primary. Сначала outcome lookup для неясного COMMIT, затем допустимый repeat всей операции.

## 5. Независимые свойства прозрачности

| Свойство | Вывод для профиля |
| --- | --- |
| Единый адрес | Один клиентский endpoint; его отдельная HA не подразумевается. |
| Обнаружение primary | libpq → od-rw → pb1/pb2/pb3 → локальный PG. Каждый внутренний PgBouncer fixed-host S; TSA внешнего Odyssey проверяет конечный PG. |
| Сохранение клиентского соединения | Не обещается при потере используемого backend или первого endpoint; detached клиенты могут иметь другой исход. |
| PG-сессия | S сохраняет affinity только пока жив конечный backend; T ограничен конкретной виртуализацией. |
| Открытая Tx | Не мигрирует при failover. |
| Исход выполнявшейся операции | При потере ответа может быть неизвестен; универсального request-ID реестра нет. |
| Сохранность ACK | В ASYNC не гарантируется на будущем primary; SYNC зависит от условий и правил выбора. |
| Reconnect / retry | Приложение использует libpq reset/new connect, восстанавливает контекст и безопасно определяет outcome. |

## 6. Пользовательские плюсы и минусы

- **+** Patroni автоматизирует promotion и rejoin: приложению не нужно самому выбирать историю или запускать recovery.

- **+** TSA может выбирать новый final primary без изменения списка PG endpoints при выполнении условий топологии.

- **+** Ограничение и переиспользование backend-соединений дают admission control; T позволяет мультиплексирование при совместимом workload.

- **−** DCS и peer REST добавляют условия восстановления; live PG host не означает доступную запись.

- **−** Пулер добавляет очередь, отдельный lifecycle и точку отказа; T меняет session contract. Выигрыш throughput не измерен.

- **−** Второй слой даёт вложенные очереди и protocol compatibility obligations. Нельзя обосновать его пользу только тем, что оба проекта существуют.

- **−** Consul session и локальный agent добавляют собственные пути отказа. Замена DCS не исправляет потерянные COMMIT responses и session continuity.

## 7. Границы и незакрытые вопросы

Общие O: точные задержки/SQLSTATE конкретных wire failures, все interleavings одновременных отказов, extension-specific session state и полный pipeline contract не измерены/не доказаны. Отсутствие runtime-проверки не превращает установленный локальный механизм в гипотезу, но не позволяет обещать end-to-end availability.

Для этой композиции: требуется проверка end-to-end Cancel/startup/GUC/prepared на обоих звеньях; T/P не наследуют full session semantics от внешнего S.

[Общая карта покрытия](../coverage-matrix.ru.md) · [Сравнение и требования PGiraffe](../comparison.ru.md)
