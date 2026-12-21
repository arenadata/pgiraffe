# armantarkhanian/pg-raft


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`270dcdbe8700f88c6fe090575a91e227b8ceb56d`](https://github.com/armantarkhanian/pg-raft/tree/270dcdbe8700f88c6fe090575a91e227b8ceb56d). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/armantarkhanian--pg-raft`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Подтверждён identical store.rs при отличающемся supervisor: pin0.7.2 не содержит новых adoption/post-repoint timeline probes, использует старый watchdog path. Общий store не переносит supervisor fixes0.7.7. Build/runtime tests не запускались; полный branch safety/host pause частичен.

## Семейство HyperionDB, не WAL Raft dirac
Во входных материалах alias без commit; указанная ревизия — HEAD, разрешённый 2026-12-17. Здесь `pg_replica` **0.7.2**, в отдельно закреплённом HyperionDB **0.7.7**. Локально `src/store.rs` byte-identical, supervisor/failover/runtime отличаются. Семейство не является одним деревом.

Runtime создаёт OpenRaft с persistent adapters; команда `Decision {seq,primary}`, ranking scalar LSN/role/ID. [Создание](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/raft_node.rs#L53-L82), [payload/ranking](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/failover.rs#L34-L49). Fencing сохраняет sync waits, включает default read-only, настраивает sync names, затем unfence. [Actions](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600). SQL/WAL в Raft не помещаются. JSON durability vote/log/FSM/snapshot общая с byte-identical [HyperionDB store](../hyperiondb/README.ru.md).

Native PG streaming/MVCC, script rejoin, lease/contact assumptions отделены от control consensus. Default-read-only не доказывает остановку открытой пишущей транзакции/privileged override. SQL ReadIndex/dedup/session migration не установлены. Q4/Q8–Q10/Q13–Q17: fork delta; native-WAL Q1–Q3/visibility Q16–Q20 alias не решает.

## Доступность и лицензия

- `armantarkhanian/pg-raft`: публичные исходники; основание лицензии: [LICENCE (AGPL-3.0)](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/LICENCE).

**Перепроверка helper source:** shipped rejoin/watchdog прослежены. Inplace stop failure игнорируется; failed rewind может перейти к destructive reclone; final start failure может скрыться log. Watchdog пытается read-only/reload без confirmed process/backend fence. Deployed settings unknown. [Трасса](architecture-analysis.ru.md).
