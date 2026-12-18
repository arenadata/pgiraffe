# sorintlab/stolon: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `bcea7a7548d5e2af95025cefbfd526f98c15b5e6`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Desired state и завершённое data state

Elected sentinel пишет revision-CAS ClusterData в DCS; keepers приводят PG к нужным generation/role/config; proxy использует выбранный master. Etcdv3 election — leased concurrency.Election; log/vote/snapshot durability принадлежит backend. go.mod закрепляет etcd client revision 8a03d2e9614b, не deployed server revision. Настройки durability сервера из client dependency не выводятся. [1](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120)

При sync replacement sentinel сохраняет прежних standbys и добавляет новых: промежуточный old+new set. Публикует Spec и пересекает Status sync с Spec. Eligibility использует reported+specified sync sets, не принимает desired state за выполненную репликацию. Minimum count добавляет fake participant для блокировки commits вместо скрытого ослабления. Это generation/convergence, не membership Raft voters. [2](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1368-L1436)[3](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040)

Keeper startup ограничивает normal-user HBA до sync готовности, затем promotion/slots. Различает rewind/resync и фиксирует local progress после convergence. При GetClusterData error итерация возвращается, не останавливая PG в этой ветке. У proxy есть независимый timeout: stop listening/close connections. Это fence управляемого трафика, само по себе не закрывающее direct PG connection к изолированному keeper. [4](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)[5](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335)

## Crash/client boundary

DCS ClusterData, keeper local state и PGDATA независимы. Crash между desired generation и PG action вызывает повтор convergence; после action до local progress нужна сверка реальной role/config. DCS snapshot не physical backup. Возврат old primary требует timeline/WAL-aware rewind/resync, не metadata suffix truncation. Per-SQL Raft cursor отсутствует. [4](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)

SQL/follower reads сохраняют штатные PG snapshots/replay. Proxy смена destination/timeout рвёт сессии; in-flight COMMIT может иметь unknown outcome, ClusterData generation его не дедуплицирует. Proxy-only deployment и direct users имеют разные fencing assumptions. Whole-host pause и durability external server не проверены. Distributed/author tests не запускались; установлены перечисленные transition/timeout ветки, не полная сохранность acknowledged history.

## Границы PG и протокола

WAL insert/write/flush, eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks и redo в проверенных путях остаются штатными. Orchestration перенастраивает sync и вызывает promote/rewind/clone; per-record Raft hook/custom rmgr не установлен. Обычный sync COMMIT primary ждёт до ProcArray removal; page changes/local commit status, visibility, follower replay и reply различаются. Cancellation/settings/restart требуют отдельного разбора. См. [native boundary](../pg-integration-boundaries.ru.md). Metadata barrier не обновляет старый transaction snapshot.

| Требование → реализация | Статус доказательства |
|---|---|
| Figure 2 stable vote/log до ответа | External DCS server contract/version здесь не проверен; PG data certificate отдельно |
| §5.4/§5.4.2 freshness/current-term | External server protocol не доказан по source; keeper data eligibility отдельно |
| §6 membership | Control voters, sync ACK participants и eligibility различаются |
| §7 snapshot/install | Control snapshot не PGDATA и не repair speculative pages |
| §8 reads/retries | Общие SQL ReadIndex/durable request-result dedup/transaction migration не установлены |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Control progress не complete-record end LSN |
| Q3 | Election/lease generation отдельно от timeline |
| Q4 | Durable control state плюс PG WAL/data, trace выше |
| Q5 | Граница control command/rule, не WAL record |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | Control snapshot progress/config; checkpoint отдельно |
| Q10 | Physical prefix — history/eligibility, не equal control index |
| Q11 | Offline rewind/rebuild/external rejoin; truncation control недостаточна |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | Physical clone/catch-up отдельно от control snapshot/admission |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | Metadata barrier не фильтрует speculative SQL snapshots |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Native current-term certification inherited WAL не установлена |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`internal/store/etcdv3.go:88–120`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120)
2. [`cmd/sentinel/cmd/sentinel.go:1368–1436`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1368-L1436)
3. [`cmd/sentinel/cmd/sentinel.go:1005–1040`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040)
4. [`cmd/keeper/cmd/keeper.go:1040–1064`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)
5. [`cmd/proxy/cmd/proxy.go:297–335`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335)
