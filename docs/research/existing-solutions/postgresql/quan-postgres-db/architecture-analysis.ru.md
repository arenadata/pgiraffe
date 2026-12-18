# jianshangquan/quan-postgres-db: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `f407e6d251485ec7462f9e3d471e1ff4a4301ac4`. Прицельный source review; полный lifecycle-аудит не завершён.

## Две реализации и граница PG

Rust — volatile custom Raft/object-store прототип с archive_command от stock postgres:16-bookworm. SQL local commit не ждёт этот Raft quorum. Archive script выводит demo position из последнего слова filename с равными start/end, не проверенный native LSN range. Go stack — отдельный file-backed append/quorum эксперимент; гарантии и дефекты Rust Raft на него не переносятся. Совпадение имён с Neon safekeeper не делает протоколы одинаковыми.

Исходники: [database-rust/compute/Dockerfile:1–14](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/Dockerfile#L1-L14), [database-rust/compute/scripts/archive_wal.sh:1–26](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/scripts/archive_wal.sh#L1-L26).

## Rust protocol и restart

Constructor инициализирует term/vote/log/commit/applied в RwLock<State>, без recovery из object storage: stable vote/log отсутствуют. Vote сравнивает freshness term-first, но campaign после await replies становится leader без финальной проверки role/term кампании. Follower проверяет predecessor, добавляет conflicts, затем возвращает весь local tail как match_index и ограничивает leader_commit local tail. Более точный sender-derived сценарий: новый leader имеет tip=2 из старого term, follower — более длинный uncommitted suffix до 5. Leader шлёт heartbeat prev=2 без entries и commit<=2. Follower сообщает match=5, хотя доказал только prefix 2; leader ставит next_index=6. Следующий replicate_to с local log len=3 (или 4 после одного propose) берёт slice [6..] и может panic. Само commit-cap правило handler также нарушает Figure 2, но heartbeat prev=2 с commit=5 не генерируется этим обычным sender, который посылает весь suffix; это не заявляется как endogenous safety schedule. Runtime reproduction пока нет.

Исходники: [database-rust/src/raft/mod.rs:67–111](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L67-L111), [database-rust/src/raft/mod.rs:266–329](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L266-L329), [database-rust/src/raft/mod.rs:485–569](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L485-L569).

[replicate_to:343–396](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L343-L396).

## Эффекты и acknowledgment

apply_loop увеличивает last_applied под lock до await apply_entry. Object-store put_wal, get/put meta и callback — независимые эффекты; ошибка только логируется, цикл продолжается. propose ждёт last_applied>=target, поэтому может подтвердить pending или failed effect. Crash забывает и cursor, и log. S3 objects не образуют восстанавливаемый replicated FSM. Fan-out запускается best effort; custom decoder FPI1 pageserver не native PostgreSQL redo. State-complete snapshot/install, membership change, linearizable SQL read и durable client-result ledger в проверенном Rust пути отсутствуют.

Исходники: [database-rust/src/raft/mod.rs:177–259](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L177-L259), [database-rust/src/raft/mod.rs:416–480](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L416-L480), [database-rust/src/wal.rs:1–52](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/wal.rs#L1-L52), [database-rust/src/rpc/safekeeper.rs:27–69](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/rpc/safekeeper.rs#L27-L69).

## Go persistence устроена иначе

Go serveConn создаёт timeline, вызывает Wal.Append и пишет ACK лишь после успеха. Append держит process mutex, объединяет incoming/existing frame, пишет temp, f.Sync, close, rename, sync WAL directory, обновляет metadata и sync timeline directory до возврата flush position. Здесь есть реальный file-durability path, в отличие от Rust volatile log. Он не устанавливает consensus history identity: background peer pull и frame preference требуют term/history conflict rules; quorum числовых positions недостаточен. Crash между durable frame и metadata может оставить extra frame с lagging tip; полный startup reconciliation не установлен. Потеря archive ACK вызывает storage retry, но не миграцию SQL sessions и не SQL exactly-once.

Исходники: [database-go/safekeeper/src/main.go:167–198](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-go/safekeeper/src/main.go#L167-L198), [database-go/safekeeper/src/wal/wal.go:80–180](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-go/safekeeper/src/wal/wal.go#L80-L180).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| Rust State; RaftNode | Volatile RwLock | Vote/log/commit/applied | Constructor reset; stable recovery нет |
| Rust objects; object store | Независимые fallible writes | Cursor раньше effect | Нет atomic FSM/cursor recovery |
| Go frames/meta; Wal | File sync, rename, directory sync | Frame затем tip metadata | Reopen работает; interrupted pair не закрыта |
| PGDATA compute | Native PG local persistence | COMMIT раньше archive delivery | Нет selected-history compute repair |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| Term/vote/log → Rust State |volatile reset; устойчивость отсутствует |
| Apply → object store |cursor перед fallible effect; граница дефекта установлена |
| Go frame → durable file |sync до ACK; consensus history не установлен |
| PG COMMIT → archive |асинхронно; SQL quorum barrier отсутствует |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Archive хранит PG bytes; decoder custom |
| Q2 | Demo positions не native record-end |
| Q3 | Rust term отдельный, volatile |
| Q4 | Stable Raft state Rust отсутствует; Go отдельно |
| Q5 | Archive segment и Command entry различны |
| Q6 | Election no-op не найден |
| Q7 | Нет PG consensus rmgr |
| Q8 | Rust log term/index volatile; native-WAL term-map recovery нет. |
| Q9 | Нет state-complete consensus snapshot |
| Q10 | Follower tail завышает proven prefix |
| Q11 | Compute repair protocol не установлен |
| Q12 | Admission bound не измерен |
| Q13 | Нет измерений repair |
| Q14 | Нет защиты speculative pages |
| Q15 | Trusted bootstrap не реализован в Rust пути |
| Q16 | Archive асинхронен, SQL commit barrier нет |
| Q17 | Нет SQL read authority barrier |
| Q18 | Publication scheme не установлена |
| Q19 | Неприменимо к archive consumer |
| Q20 | Нет native inherited-suffix certification |

## Проверки и незавершённое

Выполнено `/usr/local/go/bin/go test ./src/wal -run TestAppendReopenServesFrame -count=1 -v` с внешними GOCACHE/GOMODCACHE: PASS, 0.014 s. Это upstream unit test реального Go Wal.Append/reopen, не PG integration, не power loss и не Raft test. Rust toolchain в PATH отсутствует; isolated installation не выполнена, Rust runtime schedules не испытаны. Полный Go quorum/history protocol и compute repair остаются открыты.

[Краткое досье и ранее проверенные источники](README.ru.md).
