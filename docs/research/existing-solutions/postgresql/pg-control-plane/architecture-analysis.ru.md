# pgElephant/pgControlPlane: архитектурный разбор

Source `d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7`, review 2026-12-18.

## Выбор executable меняет вывод

Есть два связанных source trees. Root main.go запускает top-level reconciler, file-backed prototype store и handlers. Его promotion client вызывает `/v1/commands/promote`; agent/agent.go лишь журналирует запрос и отвечает 200 — ACK stub. Makefile build/Dockerfile выбирают cmd/server: internal/reconciler, PG catalog и internal/agent.Coordinator. cmd/agent регистрирует `/api/v1/commands` и реально запускает pg_ctl promote. Прежний prototype selection не описывает image path. [1](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/Makefile#L33-L44)[2](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/server/main.go#L79-L94)[3](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)

Но выбранный internal/reconciler не компилируется при pinned SHA: recordEvent оставляет unused query и применяет type assertion к concrete *cluster.Manager. Go1.26.2 test во внешней копии воспроизвёл compiler errors354/359. Readonly attempt сначала остановился на missing go.sum; dependency resolution только в копии дошёл до compile. Отдельный prototype author unit test прошёл. Сервис не запускался. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)

## Реализованный intent без заявления о runnable server

Internal loop читает catalog, ограничивает concurrency semaphore, выбирает up replica по priority+health−lag/resource penalty. Это не WAL prefix/sync-ACK eligibility. При unhealthy primary меняет OLD catalog role на replica, не вызывает SendDemoteCommand. Затем promoteNode: SafePromote ждёт HTTP200 до нового role; async публикует role одновременно с goroutine promotion. Retry проверяет status, не durable result identity. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)[5](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/agent/coordinator.go#L245-L319)

Agent ждёт pg_ctl promote и возвращает ошибку, но executeDemote возвращает nil без действия. Даже дополнительный вызов SendDemoteCommand не доказал бы physical fence. Prototype endpoint — другая stub-реализация. [3](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)

## State/recovery

| Состояние | Владелец и граница |
|---|---|
| Cluster/node roles, registration | обычный PG management catalog, отдельно от managed node effect |
| Prototype backup jobs | local file store root executable |
| Managed PGDATA/WAL | внешние узлы, native promote/replay |
| HTTP attempts/results | retry/volatile response; atomic effect/result ledger не установлен |

Crash после catalog demotion до promotion меняет metadata, не останавливая old primary. После remote promotion до catalog update остаётся незаписанная смена роли; следующий loop использует catalog/status, не durable promotion transaction. Controller leader lease/consensus fence в обоих reconciler не установлен. Orchestrator генерирует и журналирует pgraft GUC, не применяет. Linked Raft engine/joint membership/snapshot install/SQL visibility certificate не установлены. [4](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)[6](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265)

Executable/stub boundary и failing build trace закрыты. Runnable consensus/failover guarantee из pinned tree не следует. External pgraft engine вне management module; repair/session unknown outcomes отдельны от catalog durability.

## Граница PostgreSQL и management

Выбранный agent реализует native pg_ctl promote, но demote — no-op; root/prototype promotion лишь HTTP ACK stub. Выбранный internal server не компилируется при этом pin. Durability management catalog SQL не равна replicated controller log, exclusive leader lease или PG data certificate. Native WAL/SyncRep/MVCC относятся только к фактически настроенному managed PG deployment; общий [native trace](../pg-integration-boundaries.ru.md) не доказывает gates этого controller.

| Реальное обязательство | Граница доказательства |
|---|---|
| Controller exclusivity | Implemented internal consensus/leader lease не установлен |
| Durable metadata | Обычные PG catalog transactions отдельно от managed-node effects |
| Promotion/fencing | Native promote есть; demote stub, old-role catalog update не stop |
| Snapshot/bootstrap | Controller snapshot/install protocol не установлен; PGDATA installation не выведен |
| Reads/retries | HTTP retries без durable result identity; SQL ReadIndex/dedup path не установлен |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Controller replicated-log progress нет; catalog revision не WAL entry identity |
| Q3 | Controller election term/lease generation не установлен |
| Q4 | Management PG catalog и независимые managed-node WAL/PGDATA; internal Raft store нет |
| Q5 | HTTP command attempts/catalog transactions; replicated entry boundary нет |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | Controller snapshot/configuration recovery protocol не установлен |
| Q10 | Heuristic priority/health/lag ranking не proven WAL-prefix eligibility check |
| Q11 | Demote stub; полный fenced former-primary rejoin path не установлен |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | State-complete PG bootstrap/consensus snapshot installation не установлены |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | Implemented controller quorum read barrier для SQL snapshots отсутствует |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Native current-term certification inherited WAL не установлена |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`Makefile:33–44`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/Makefile#L33-L44)
2. [`cmd/server/main.go:79–94`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/server/main.go#L79-L94)
3. [`cmd/agent/main.go:242–310`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/cmd/agent/main.go#L242-L310)
4. [`internal/reconciler/reconciler.go:195–359`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/reconciler/reconciler.go#L195-L359)
5. [`internal/agent/coordinator.go:245–319`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/agent/coordinator.go#L245-L319)
6. [`internal/orchestrator/orchestrator.go:228–265`](https://github.com/pgElephant/pgControlPlane/blob/d2fa9e549c26bffffd86b66b9dc6fa3aa56a53d7/internal/orchestrator/orchestrator.go#L228-L265)
