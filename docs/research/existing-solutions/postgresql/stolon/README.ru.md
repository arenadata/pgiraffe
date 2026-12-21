# sorintlab/stolon


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`bcea7a7548d5e2af95025cefbfd526f98c15b5e6`](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/sorintlab--stolon`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены old+new sync-set convergence, reported/spec eligibility и strict placeholder. Keeper GetClusterData error возвращается без stop в этой ветке; proxy timeout закрывает managed connections. Direct clients/paused host требуют отдельных deployment assumptions. Distributed/author tests не запускались.

## Архитектура и границы
Внешняя HA-оркестрация: выбранный sentinel публикует desired state в store, keepers управляют PG, proxies маршрутизируют к master. При etcd/Consul метаданные защищает **Raft внешнего store**. Поддерживаемый Kubernetes store не следует называть встроенным Raft Stolon. SQL/WAL PG отделены от consensus store.

etcdv3 adapter делает revision-CAS transaction, sentinel leadership — leased `concurrency.Election`. [CAS](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120), [выборы](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L194-L219). Log/vote/current-term commit/snapshots DCS — ответственность backend, собственного Stolon WAL consensus engine здесь нет. PG использует physical streaming, sync settings, slots, promote, rewind/basebackup.

## Реальный data/failover path
SQL -> исполнение/страницы/WAL PG -> native replication -> optional sync wait -> обычная MVCC-публикация на primary. Sentinel проверяет health/timeline/lag; sync mode допускает replacement из пересечения reported и specified synchronous standby. [Порядок/admission](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L702-L730), [sync selection](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040). DCS majority не равно data majority PG: сохранность зависит от дополнительной policy и завершённых смен sync list.

После restart keeper может ограничивать HBA обычных пользователей до синхронизации configured standby, затем вызывает native promote и управляет slots. Это startup admission, не per-record Raft barrier. [Keeper](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1512-L1549). Replay физической standby не имеет DCS commit gate; обычная MVCC-публикация синхронного COMMIT на primary ждёт до удаления из ProcArray. Физические изменения и видимость на primary/standby нужно разбирать отдельно ([подробнее](../pg-integration-boundaries.ru.md)). Rejoin различает rewind и full resync при недоступном WAL. [Repair](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1343-L1365).

## Fencing, membership, клиент
Независимый timeout proxy сбрасывает destination и закрывает соединения при зависшей проверке. Это fencing **proxy traffic**, не всех direct clients/зависшего primary; полное доказательство требует keeper stop path и network policy. [Timeout](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335). Продолжение in-flight SQL transaction и serial-number deduplication не установлены. Состав etcd/Consul, keeper metadata, sync participants и physical copy — разные операции. Snapshot backend не наполняет PGDATA.

## Доступность и лицензия

- `sorintlab/stolon`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/LICENSE).
