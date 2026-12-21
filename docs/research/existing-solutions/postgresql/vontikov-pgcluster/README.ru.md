# vontikov/pgcluster

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5`](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/vontikov--pgcluster`. Исходники проекта не изменялись.

## Вывод и реальный путь
Go HA agent использует **внешний mutex/dictionary service**, Stoa или etcd; PG writes в Raft log не помещает. Stoa — отдельная dependency (`811098950613`), точный загруженный client/mutex module исследован в deep review; полные server consensus/time semantics остаются вне установленной области. Adapter создаёт Stoa mutex/dictionary или etcd leased concurrency mutex. [Stoa](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/stoa.go#L28-L69), [etcd](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L34-L88).

Replica пытается взять mutex, при успехе promote локального PG, ждёт окончания recovery и публикует master-info. На этом пути нет WAL quorum certificate/last-log freshness. Проверка alive master тестирует доступность PG; потеря external lease сама по себе здесь не является data fence. [State/action](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L267-L360). Promote создаёт штатный trigger file и опрашивает recovery, backup — отдельный lifecycle PG. [PG action](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/pg/pg.go#L310-L365).

```text
mutex + master-info -> внешний consensus Stoa/etcd
SQL -> штатный PG -> WAL streaming/replay
mutex winner -> native PG promote -> dictionary publication
```

Snapshots/membership control store не наполняют PGDATA и не удостоверяют WAL-префикс кандидата. Внешне заданные sync settings ещё нужно связать с eligibility. SQL execution/visibility/feedback остаются native, не Raft apply. SQL ReadIndex, retry deduplication, connection migration не установлены; `gateway` обслуживает HTTP control/metrics, не PG-wire consensus.

## Доказательность, риски, PGiraffe
Прочитаны adapters, sentinel и PG actions; авторские тесты/сервисы не запускались. Условный сценарий: отставшая replica выигрывает mutex после недоступности старого PG и без data admission становится primary, не имея подтверждённого WAL. Потеря не воспроизведена. Q4/Q8–Q10/Q13–Q17: external consensus требует **и** data-history eligibility, **и** исполнимого primary fencing. Deep review установил: checkMaster проверяет только PG Alive, без session-loss fencing; смена master использует Stop/Backup/Start. Далее: полные Stoa server semantics, исполнимый lease-loss stop и deployment data eligibility. Это не образец data-plane Raft.

## Доступность и лицензия

- `vontikov/pgcluster`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
