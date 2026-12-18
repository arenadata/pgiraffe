# psqlmaster/gorgona


[Подробный разбор архитектуры и executable paths](architecture-analysis.ru.md).

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd`](https://github.com/psqlmaster/gorgona/tree/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/psqlmaster--gorgona`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены timed candidate/leader conflicts, startup gates и verified-promotion publication. Реальный demote_node с mocked systemctl exit1 выставил STANDBY/fenced=True; сервис не запускался. Epoch files best-effort, replicated log/snapshot/exclusive durable votes отсутствуют. Distributed split brain не воспроизведён.

## GFM — реальный PG HA plugin, но Raft не установлен
Корень проекта — P2P scheduler, **однако `plugins/gfm` содержит отдельный Python failover manager PG**. Он передаёт candidate/leader/replication status/epochs, не Raft command log. Нельзя исключать весь repo только по root description. [Plugin contract](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/readme.md#L1-L40).

Network quorum считает distinct TCP-reachable nodes/optional mesh presence, не exclusive durable RequestVote grants и не holders WAL. Election увеличивает/пишет epoch, шлёт candidacy и promote, если за timeout нет superior candidate. [Quorum](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363), [election](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337). Persistence — temp+replace без file/directory fsync; read error даёт zero, write error логируется без остановки. [Persistence](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224). Это custom protocol, не election safety Figure 2.

Fencing вызывает `systemctl stop`, затем помечает fenced без проверки return code в методе. Rebuild использует native pg_rewind/fallback basebackup. [Fence](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L599-L608), [repair](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300). Proof obligation: failed stop/asymmetric TCP reachability; count reachable сам по себе не доказывает exclusive primary. Split brain не воспроизводился.

Топология: mesh authority/epoch files + native physical WAL/replication. Data quorum commit/apply gate, полный Raft membership/snapshot/SQL ReadIndex/dedup не установлены. Witness не является WAL replica. Q4/Q8–Q10/Q13–Q17: **custom HA analogue**, не standard Raft-for-PG engine. Выполнен isolated mocked-stop check без privileged scripts/systemd/DB. Далее: distributed message/timing, sync eligibility, успешный physical stop, power-loss durability, driver outcomes. Root-only classification пропустила бы plugin.

## Доступность и лицензия

- `psqlmaster/gorgona`: публичные исходники; основание лицензии: [license.txt (BSD-style)](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/license.txt).
