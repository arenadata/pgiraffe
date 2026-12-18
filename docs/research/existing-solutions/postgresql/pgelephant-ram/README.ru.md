# pgElephant/ram

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`be10315f3dd94f5492a26c596787b36d1410c2f6`](https://github.com/pgElephant/ram/tree/be10315f3dd94f5492a26c596787b36d1410c2f6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--ram`. Исходники проекта не изменялись.

## Отдельная ревизия, не текущий pgraft engine
C `ramd` HA daemon и bundled старый C/Go `pgraft`. Это отдельная линия от [standalone pgraft](../pgelephant-pgraft/README.ru.md): bundled runtime использует **etcd MemoryStorage**, не standalone persistent adapter. [Init](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L273-L302). Ready вызывает MemoryStorage SetHardState/Append, Advance, публикует C state; `HardState.Vote` ошибочно интерпретируется как elected leader ID. Vote — за кого узел голосовал, не кто победил. [Ready](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L1577-L1626).

ramd действительно вызывает SQL `pgraft_init/start/is_leader/get_leader/add_node` через libpq. Failover trigger проверяет primary failure и отдельный `ramd_cluster_has_quorum`; promote продолжается при ошибке stop replication, затем вызывает native PG action. [Adapter](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_pgraft.c#L155-L220), [trigger](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L53-L70), [promotion](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L212-L248). Эти вызовы не помещают SQL/WAL в Raft и не доказывают data eligibility.

Топология: volatile election/control history + native PG WAL/daemon metadata. Restart PG может стереть выборы, MemoryStorage не даёт durability Figure 2. Sync settings, backup/basebackup, role orchestration отделены; WAL commit-index/replay/MVCC gate не установлен. Membership RPC не доказывает PGDATA catch-up, metadata snapshot не равен physical backup. Client sockets/outcome/dedup/SQL ReadIndex вне пути.

Прочитаны build wiring, bundled storage/Ready, daemon adapter/failover. Сборка, авторские тесты, privileged scripts не запускались. Q4/Q8–Q10/Q13–Q17: полезно различать версии семейства, **vote/leader** и **Raft/daemon quorum**. Далее: полный diff, durable store, data admission/fencing. Надёжность не сертифицирована.

## Доступность и лицензия

- `pgElephant/ram`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/LICENSE).


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
