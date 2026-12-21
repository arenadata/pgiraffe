# hanzoai/sql: архитектурный разбор

Source `ad40d55ca2242662b5806707aa8ba19845da210c`, review 2026-12-18.

## Точная dependency и реальный runtime

sqlha main создаёт kine.NewStore и передаёт NewSupervisor, не QuorumStore/SQLCoordinator certificate path. Точный hanzo.ai/ha v1.1.3 загружен из Go module proxy; origin commit45d49b17450d8cdc13b67b74e91aa4efcd6675b0. Kine.Store использует etcd-v3 Get/Txn: Create сравнивает ModRevision=0; CAS — expected ModRevision и JSON put, иначе get. RPC error reset/rotate client и return failure. TTL — JSON ExpiresAt с client check, не etcd TTL lease. Adapter не fsync и не доказывает server consensus. Durable algorithm/version configured hanzod/Kine service из client package не установлен; vanilla Raft не заявляется. [1](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)[8](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/kine/kine.go#L374-L447)

Lease epoch, PG hanzo_ha_fence row и native WAL — независимые stores/authorities. highWaterEpoch/writeAuthorized volatile. Reconcile читает lease, unknown/regressive fail closed, renew CAS; takeover expired foreign lease только enabled. CAS ACK удостоверяет metadata при server contract, не user WAL. [2](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L699)

## Discovery gap executable

NewSupervisor сохраняет opts.Candidates без default. Main передаёт только Logger: provider nil. handleExpiredLease использует singleton local candidate, не observed cluster maximum. Remaining healthy standby count вычисляется из того же списка. При default FinancialSyncStrict, MinSyncStandbys=1, без override healthyPeers=0 запрещает CAS через Evaluate. StandardAsync позволяет self-only selection с допустимой потерей данных. Injected providers тестов не runtime discovery. Библиотечный selector фильтрует health/recovery/exact timeline, затем replay LSN/sync/ID, но отсутствующий peer выбрать не может. [1](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)[3](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1027-L1118)[9](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L159-L190)

## Promotion/fence/repair

В разрешённом takeover CAS до pg_ctl promote; promotion failure оставляет won lease до expiry/reconcile. Controller ждёт promotion. ensurePrimaryFenced сначала ставит default read-only OFF/reload, затем создаёт/повышает/проверяет fence row и завершает stale non-superuser backends. Потом публикует writeAuthorized. Gateway открывается после row check, direct PG — другая граница. Row проверяет supervisor периодически, не каждый произвольный SQL COMMIT. [4](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)[5](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L374-L400)

Demotion сначала сбрасывает volatile authority, затем read-only ON/reload/termination, объединяет ошибки, не stop PG. PQ ZAP закрывает connections периодически, проверяет authority до/после handshake; frozen supervisor/proxy и privileged direct backend требуют deployment fence. Rejoin RoleDemoted делает stop→rewind→standby config→start, ошибка останавливает цепь. Volatile RoleDemoted теряется при supervisor restart: нужна сверка actual PG role/persisted config, нельзя предполагать продолжение прежней ветки. [4](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)[6](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L969-L1007)[7](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397)

## Crash/effect и validation

CAS→promotion, promotion→row, read-only OFF→row check, row→gateway authority и stop→rewind→start независимы. Atomic cross-store install/PGDATA snapshot с epoch не установлен. Native sync COMMIT/visibility/replay сохраняются; CAS не SQL ReadIndex/transaction migration/durable dedup. Lost COMMIT reply неизвестен.

Go1.27.1 получен во внешний cache. Selected tests unchanged module остановились на dependency setup: github.com/luxfi/consensus v1.36.95 и luxfi/crypto v1.20.2 не загрузились (GitHub запросил недоступную authentication). Test cases не выполнялись. Exact source/wiring разобраны без подмены compiler/go.mod. PG/hanzod не запускались. Установлены client adapter, nil runtime discovery, default strict refusal, local ordering. Частичны/недоступны deployed server protocol/persistence, полный restart/frozen-host SQL contract.

## Native PG и external-authority boundary

Local supervisor меняет PG defaults, исполняет fence-table SQL и native promote/rewind/start. Это отдельно от CAS storage Kine-compatible service. Server implementation/durable voting-log protocol/snapshot recovery в этом исследовании недоступны; client Txn не доказывает Figure2/§5.4. Fence table — local native PG state, не snapshot external FSM. Native SyncRep/ProcArray и исключения разобраны [отдельно](../pg-integration-boundaries.ru.md).

| Граница / контракт | Реальное доказательство |
|---|---|
| Exclusive lease update | Client ModRevision CAS; server atomicity/durability предполагается, не source-proved |
| Epoch continuity | External JSON lease/local PG fence row; highWaterEpoch volatile |
| Membership/snapshots | Server protocol недоступен; InstallSnapshot из client package не выводится |
| SQL authority | Supervisor/proxy gates/termination; нет automatic epoch check произвольного COMMIT |
| Reads/retries | Metadata read не обновляет SQL snapshot/не дедуплицирует unknown outcome |

## State и crash windows

| Состояние / владелец | Persistence/recovery | Crash/error boundary |
|---|---|---|
| Lease JSON/ModRevision / external service | Txn API; server restart/persistence не установлены | CAS timeout — uncertain result, не доказательство отсутствия изменения |
| hanzo_ha_fence / local PG | Native SQL/WAL, отдельно от CAS | Crash между updates может оставить lease/row разными |
| role, highWaterEpoch, writeAuthorized / supervisor | Volatile; lease/PG probes | Прежний RoleDemoted не durable restart intent |
| PGDATA/standby config / process controller | Native recovery/rewind и отдельные actions | Stop→rewind→configure→start не atomic install |
| PG read-only и proxy opening | GUC off до row check; proxy flag после | Direct/proxy clients имеют разные exposure windows |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Control progress не complete-record end LSN |
| Q3 | Election/lease generation отдельно от timeline |
| Q4 | External CAS с непроверенной server durability плюс local PG fence row/WAL |
| Q5 | Lease JSON CAS interface; server entry boundary недоступна |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | External server snapshot/config recovery недоступны; PG checkpoint отдельно |
| Q10 | Library exact-timeline selector фактически self-only в main; cluster history eligibility не установлена |
| Q11 | Offline rewind/rebuild/external rejoin; truncation control недостаточна |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | Stop/rewind/configure/start — отдельные native actions; epoch-bound physical install proof отсутствует |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | External CAS authority не устанавливает SQL fresh-snapshot/speculative-state barrier |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Native current-term certification inherited WAL не установлена |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`cmd/sqlha/main.go:65–80`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L65-L80)
2. [`cmd/sqlha/supervisor.go:638–699`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L699)
3. [`cmd/sqlha/supervisor.go:1027–1118`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1027-L1118)
4. [`cmd/sqlha/supervisor.go:823–921`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L823-L921)
5. [`cmd/sqlha/main.go:374–400`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/main.go#L374-L400)
6. [`cmd/sqlha/supervisor.go:969–1007`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L969-L1007)
7. [`cmd/sqlha/pq_zap.go:384–397`](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397)
8. [Kine CAS client](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/kine/kine.go#L374-L447)
9. [Durability Evaluate](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L159-L190); [selector](https://github.com/hanzoai/ha/blob/45d49b17450d8cdc13b67b74e91aa4efcd6675b0/adapters/sql.go#L730-L763).
