# armantarkhanian/pg-raft: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `270dcdbe8700f88c6fe090575a91e227b8ceb56d`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Граница fork

Дерево — pg_replica0.7.2, не HyperionDB0.7.7. Byte comparison подтвердил идентичный src/store.rs при двух pinned SHA: trace persistence/apply/snapshot из [Hyperion analysis](../hyperiondb/architecture-analysis.ru.md) применим к этому файлу. Runtime/supervisor/failover отличаются. [1](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L236-L370)

Создаётся OpenRaft с persistent adapters; entries выбирают Decision{seq,primary}, SQL WAL несёт native PG. Supervisor сохраняет sync waits при потере authority, делает fence→sync config→unfence. Но lib.rs не содержит нового adopt_primary, asynchronous post-repoint primary timeline-history probe и replay-position helper. Watchdog использует spawn_watchdog с периодическим respawn вместо нового start_watchdog. Это source deltas, не доказательство, что каждый новый механизм исправляет correctness. [2](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600)[3](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L185-L280)

Crash между decision и SQL оставляет control intent и реальную role/config для reconciliation. JSON snapshot не восстанавливает PGDATA; scalar LSN не доказывает ancestry. Default read-only не отзывает существующую read-write transaction/direct overrides. Rejoin — настраиваемый внешний helper; shipped source разобран ниже, actual deployed path/environment unknown. SQL dedup/ReadIndex не установлены.

Установлены identical store и независимый supervisor delta. Частичны watchdog lifetime, все safety deltas, snapshot/restart windows и frozen-host fence. Build/runtime tests не запускались. Идентичность store не переносит новый repair/adoption path в этот fork.

## Границы PG и протокола

WAL insert/write/flush, eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks и redo в проверенных путях остаются штатными. Orchestration перенастраивает sync и вызывает promote/rewind/clone; per-record Raft hook/custom rmgr не установлен. Обычный sync COMMIT primary ждёт до ProcArray removal; page changes/local commit status, visibility, follower replay и reply различаются. Cancellation/settings/restart требуют отдельного разбора. См. [native boundary](../pg-integration-boundaries.ru.md). Metadata barrier не обновляет старый transaction snapshot.

| Требование → реализация | Статус доказательства |
|---|---|
| Figure 2 stable vote/log до ответа | Выше разобран control adapter/library; не data certificate |
| §5.4/§5.4.2 freshness/current-term | Свойство control log; data admission отдельно |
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

1. [`src/store.rs:236–370`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L236-L370)
2. [`src/lib.rs:532–600`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600)
3. [`src/lib.rs:185–280`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L185-L280)

## Shipped rejoin/watchdog helpers

Оба pinned дерева содержат helper source; настроенный deployed path/environment остаётся unknown. Marker mode `rejoin.sh` пишет temp+mv restart marker без fsync и делает exec immediate stop. Inplace mode игнорирует exit status immediate stop, сохраняет config, до120 раз проверяет primary recovery status и продолжает даже без успешного poll. Успешный rewind восстанавливает config; failed rewind удаляет PGDATA и запускает full basebackup; failed basebackup завершает exit1. Затем пишет standby conninfo и запускает PG, но без `set -e`/явной проверки final start: успешный log может скрыть failed `pg_ctl start`. Это source-derived error schedules, не выполненные failures. Failed stop особенно важен перед destructive fallback.

`watchdog.sh` побайтно одинаков в обоих pins. Он берёт flock, опрашивает каждые0.5s, пропускает standby и при stale wall-clock heartbeat пытается включить default read-only и reload. SQL failures не эскалируются в process kill/backend eviction. После20 failed PG probes он выходит; connect time может увеличить интервал относительно approximate10s в log скрипта. Он не fence-ит paused whole host и не отзывает существующую read-write transaction. Единственный delta rejoin.sh: новый Hyperion pin удаляет standby.signal/recovery.signal перед rewind; это source difference, не proof safety fix. Child-result/rejoining-state и restart admission ещё требуют связной parent/helper/PG трассы.

[rejoin.sh:17–72](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/scripts/rejoin.sh#L17-L72), [watchdog.sh:20–52](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/scripts/watchdog.sh#L20-L52).

Current snapshot object находится в памяти: `open` загружает durable FSM, но выставляет `snapshot=None` и snapshot_idx=0. Persisted decision/applied/membership и возможность rebuild snapshot отличаются от durable current-snapshot metadata; полная library recovery/compaction composition остаётся частичной. [store.rs:308–337](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L308-L337).
