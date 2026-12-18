# hyperiondb/hyperiondb: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `e19a55a1a0aa52dbe52fcc5c6bf8438403403f77`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Устойчивое решение и отдельная physical history

pgrx background supervision использует OpenRaft0.9.25, JSON log/vote и отдельный JSON FSM. Entries — `Decision{seq,primary}`, не SQL/WAL. Append сохраняется до callback; vote/commit сохраняют log state. Atomic save проверяет file sync, rename, directory sync; corrupt JSON вызывает panic. FSM сохраняет decision/applied/membership до уведомления supervisor. Snapshot содержит только control FSM/membership. [1](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154)[2](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L370)

loosen-follower-log-revert в OpenRaft меняет обработку отступившего previously matched follower log: warning вместо debug_assert в ветке без feature (действие assertion зависит от build). Это не восстановление PG data и не разрешение забыть election state новой incarnation. Отдельный raft directory сохраняется при rejoin, если script его сохраняет. Operational dynamic membership сверх configured initialization не установлено. [3](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L20-L42)

Supervisor собирает live gossip, требует majority и выбирает scalar highest LSN с role/ID ties. Поддерживает также adopt_primary живого non-recovery узла. Authority — recent peer contacts. SQL path делает fence до sync config и затем unfence; при потере authority сохраняет names, чтобы не освободить blocked commits. Decision и ALTER SYSTEM независимы; restart сверяет stored decision и реальную роль PG, не replay SQL entries. [4](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)

Scalar LSN не доказывает prefix между разными histories. Новый supervisor после repoint проверяет primary timeline history и вызывает rejoin при divergence; это repair, не candidate ranking. Default read-only меняет defaults будущих transactions, не проверяет generation каждого существующего COMMIT. Existing read-write transaction/direct privileged session/frozen supervisor требуют отдельного fencing contract. Watchdog внешний; freeze test не запускался. [4](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)[5](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L530-L713)

## Crash windows и статус

После decision до PG action нужна reconciliation: это не completed promotion. После promotion до sync/unfence может остаться private primary, который должен быть fenced. Log/FSM файлы независимы и требуют ordered persistence/replay. PG checkpoint/replay может материализовать WAL без SQL publication certificate decision log. Repair выполняет script, не Raft snapshot.

Установлены adapter/corruption policy, порядок sync-preserving fence, adoption/timeline-rejoin delta. Частичны whole-host/session fence, полная crash matrix, candidate ancestry, dynamic admission. Cargo/pgrx build, scripts и PG tests не запускались. Native PG отвечает за WAL/flush/SyncRep/ProcArray/MVCC; SQL ReadIndex/durable dedup bridge в проверенных модулях не найден.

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

1. [`src/store.rs:35–154`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154)
2. [`src/store.rs:236–370`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L370)
3. [`Cargo.toml:20–42`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L20-L42)
4. [`src/lib.rs:358–477`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)
5. [`src/lib.rs:530–713`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L530-L713)

[OpenRaft0.9.25 follower-revert feature](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/replication/mod.rs#L563-L585).

## Shipped rejoin/watchdog helpers

Оба pinned дерева содержат helper source; настроенный deployed path/environment остаётся unknown. Marker mode `rejoin.sh` пишет temp+mv restart marker без fsync и делает exec immediate stop. Inplace mode игнорирует exit status immediate stop, сохраняет config, до120 раз проверяет primary recovery status и продолжает даже без успешного poll. Успешный rewind восстанавливает config; failed rewind удаляет PGDATA и запускает full basebackup; failed basebackup завершает exit1. Затем пишет standby conninfo и запускает PG, но без `set -e`/явной проверки final start: успешный log может скрыть failed `pg_ctl start`. Это source-derived error schedules, не выполненные failures. Failed stop особенно важен перед destructive fallback.

`watchdog.sh` побайтно одинаков в обоих pins. Он берёт flock, опрашивает каждые0.5s, пропускает standby и при stale wall-clock heartbeat пытается включить default read-only и reload. SQL failures не эскалируются в process kill/backend eviction. После20 failed PG probes он выходит; connect time может увеличить интервал относительно approximate10s в log скрипта. Он не fence-ит paused whole host и не отзывает существующую read-write transaction. Единственный delta rejoin.sh: новый Hyperion pin удаляет standby.signal/recovery.signal перед rewind; это source difference, не proof safety fix. Child-result/rejoining-state и restart admission ещё требуют связной parent/helper/PG трассы.

[rejoin.sh:17–73](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/scripts/rejoin.sh#L17-L73), [watchdog.sh:20–52](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/scripts/watchdog.sh#L20-L52).

Current snapshot object находится в памяти: `open` загружает durable FSM, но выставляет `snapshot=None` и snapshot_idx=0. Persisted decision/applied/membership и возможность rebuild snapshot отличаются от durable current-snapshot metadata; полная library recovery/compaction composition остаётся частичной. [store.rs:308–337](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L308-L337).
