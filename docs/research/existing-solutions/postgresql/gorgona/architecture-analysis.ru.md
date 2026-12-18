# psqlmaster/gorgona: архитектурный разбор

Source `2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd`, review 2026-12-18.

## Реальный HA plugin и timing protocol

plugins/gfm — Python daemon с listener thread и supervision loop5s, без replicated command log. CANDIDATE/LEADER_STATUS несут cluster/node/epoch/scalar LSN/send time; graph — observations. TCP quorum дедуплицирует адреса, исключает self и может считать recent mesh presence при закрытом PG port. Ни reachability, ни presence не exclusive vote/durable ACK. Witness без PGDATA участвует в reachability. [1](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363)

start_election однократно проверяет quorum, повышает epoch выше local/seen, best-effort сохраняет, broadcast и sleep10s. Recent leader pulse отменяет election, иначе candidate promotes. Listener сравнивает same-epoch по LSN/name; higher-epoch rival candidate может лишь отмечаться с продолжением своих выборов. Конфликт LEADER_STATUS решается epoch, затем LSN/name и demote/rebuild проигравшего. Это resolution наблюдённого конфликта, не stable vote-grant quorum. Scalar LSN не содержит timeline ancestry. [2](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337)[3](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L947-L1031)

Promotion подтверждает отсутствие recovery до LEADER. Если PG down, удаляет standby.signal/recovery config, запускает service и ждёт; после wait перечитывает candidate role, не перезаписывая решение listener. Isolation вызывает demote_node: systemctl stop без проверки returncode, затем STANDBY/fenced=True. Реальный метод на test object при mocked subprocess return1 всё равно сообщил STANDBY/fenced=True. Сервис/PG не запускались: воспроизведена local ACK semantics, не split brain. [4](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L512-L608)

## Persistence/restart

Epoch/seen_epoch — отдельные temp+replace без fsync. Read error возвращает0; write exception журналируется без остановки. Role/fence/graph volatile. Status JSON — observability temp+replace, не WAL certificate. Startup определяет PG role, использует grace/observed epochs и может стартовать primary data без наблюдения superior leader. Это не восстановление exclusive vote: stable vote здесь отсутствует. [5](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224)[6](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1033-L1108)

Repair использует stop/reconfigure, pg_rewind с fallback basebackup; auto_rebuild блокирует election eligibility. Это physical repair, не log truncation. Native sync-set transition/WAL quorum certificate не установлен: availability observations не доказывают retention acknowledged data. Direct clients/existing sessions требуют реально успешного stop; SQL snapshots штатные, lost COMMIT reply неизвестен. [7](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300)

Установлены message ordering, promotion recheck, error/restart policy и unchecked stop. Custom safety/whole-host pause не доказаны; privileged scripts/distributed cluster/power-loss tests не запускались.

## Native PG и собственный protocol boundary

Plugin вызывает role probes, service stop/start, promotion и external rebuild scripts. SQL/WAL/replay/MVCC в этих путях штатные; replicated command log и per-WAL-entry commit/apply boundary отсутствуют. Normal SyncRep primary при внешней настройке ждёт до ProcArray removal; cancellation/restart/standby replay отдельны. См. [native PG trace](../pg-integration-boundaries.ru.md). SQL ReadIndex/durable client-result ledger не установлен.

| Обязанность собственного протокола | Механизм и граница |
|---|---|
| Exclusive authority | TCP/mesh count и timed candidacy; нет exclusive durable RequestVote/replicated log |
| Epoch continuity | Отдельные best-effort epoch/seen files; read error→0, replace без fsync |
| Conflict handling | Leader epoch/LSN/name comparison; demote/rebuild после наблюдения конфликта |
| Snapshot/bootstrap | Нет consensus snapshot/lastIncludedIndex; physical state заменяет rewind/basebackup script |
| SQL authority | Нужен успешный physical stop; fenced flag выставляется и при mocked stop failure |

## State и crash windows

| Состояние / владелец | Persistence/restart | Crash/error consequence |
|---|---|---|
| epoch, seen_epoch / GFM | Раздельные best-effort temp+replace; read error→0 | Epoch может потеряться/отступить; stable vote promise не восстанавливается |
| role, fenced, timers, graph / GFM | Volatile; actual PG role/fresh observations | Label не доказывает остановку/exclusive ownership |
| PGDATA/WAL / PG | Local recovery и external rewind/basebackup | Physical suffix/pages требуют repair; epoch file их не отменяет |
| Status JSON / observer | Best-effort replace, не authority | Stale/missing status не certifies last ACK WAL |
| Promotion/stop/rebuild / external actions | Отдельно от local role publication | Crash требует actual role recheck; failed stop может предшествовать destructive repair |

## Ответы Q1–Q20

| Q | Граница этой архитектуры |
|---|---|
| Q1 | Native WAL headers сохранены; metadata отдельно |
| Q2 | Control progress не complete-record end LSN |
| Q3 | Election/lease generation отдельно от timeline |
| Q4 | Best-effort epoch files плюс native PGDATA/WAL; durable replicated control store нет |
| Q5 | Broadcast status/candidate messages, не replicated entries |
| Q6 | Native term-start publication certificate не установлен |
| Q7 | RM_RAFT_ID в проверенном path отсутствует |
| Q8 | Native term-to-WAL map не установлен |
| Q9 | Consensus snapshot/progress нет; native checkpoint/external rebuild отдельно |
| Q10 | Scalar LSN/name ranking без установленного timeline-ancestry/matched-prefix proof |
| Q11 | Offline rewind/rebuild/external rejoin; truncation control недостаточна |
| Q12 | Измеренного divergence/admission bound нет |
| Q13 | Benchmark rewind/rebuild не выполнялся |
| Q14 | Native PG может сохранять speculative pages; prevention не установлено |
| Q15 | Native rewind/basebackup helper; consensus snapshot/admission protocol не установлен |
| Q16 | Sync wait даёт normal primary ordering, не универсальный certificate |
| Q17 | В timing protocol не установлен quorum SQL read barrier; native snapshots отдельно |
| Q18 | Нового publication-gap механизма не установлено |
| Q19 | Native standby conflicts; own-lock ReadIndex решение не установлено |
| Q20 | Native current-term certification inherited WAL не установлена |

Статусы оценивают доказательства, не сертифицируют продукт. Пометка «частично» в основном разделе сохраняется; отсутствие вне назначения проекта не дефект.

## Закреплённые источники

1. [`plugins/gfm/gfm.py:329–363`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L329-L363)
2. [`plugins/gfm/gfm.py:1300–1337`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1300-L1337)
3. [`plugins/gfm/gfm.py:947–1031`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L947-L1031)
4. [`plugins/gfm/gfm.py:512–608`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L512-L608)
5. [`plugins/gfm/gfm.py:209–224`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L209-L224)
6. [`plugins/gfm/gfm.py:1033–1108`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm.py#L1033-L1108)
7. [`plugins/gfm/gfm_rebuild.sh:269–300`](https://github.com/psqlmaster/gorgona/blob/2f7b6d5815b0afbf075ebdaff62d43d3df6cb7bd/plugins/gfm/gfm_rebuild.sh#L269-L300)

Воспроизведение: `python3 experiments/gfm_stop_failure.py --source /path/to/gorgona`. Harness проверяет SHA-256 `plugins/gfm/gfm.py` до импорта, не пишет bytecode в checkout и подменяет вызов службы; настоящий PostgreSQL не останавливается.
