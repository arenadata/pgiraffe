# Vern-AllWorks-LLC/alohadb: архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; `8d19750889d8269bbeefa65627479d676b5ff115`. Прицельный source review; полный lifecycle-аудит не завершён.

## Исполняемая область

Core WAL-as-log прототип компилируется, shared memory регистрируется; sender/receiver вызывают RaftTick при настройке. Поиск символов не обнаружил caller RaftInit, initialized остаётся false, tick выходит. commitCV имеет broadcast без backend waiter. RaftLogRecordTermStart и RaftLogIsCommitted не имеют consumers кроме definitions/declarations в проверенном source. Автор также указывает отсутствие эффекта настроек. Это значимый фрагмент дизайна интеграции, не рабочий Raft SQL commit path и не оценка остальных функций AlohaDB.

Исходники: [src/backend/replication/raft/raft.c:99–122](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L99-L122), [src/backend/replication/raft/raft.c:391–410](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L391-L410), [README.md:1882–1888](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/README.md#L1882-L1888).

## Идентичность журнала и durable state

RaftLogGetLastLSN возвращает native flush position; отдельная CopyData metadata передаёт terms/positions, streaming — WAL bytes. currentTerm/votedFor сбрасываются в shared memory при новом postmaster. TermMap — process-private static 64 ranges; отсутствие entry даёт fallback currentTerm. Это не durable/shared history map и не proof prefix identity после restart. RaftAdvanceCommitIndex захватывает RaftCtl spinlock, затем fallback захватывает его снова: если инициализировать и продвинуть commit без range, путь self-deadlock. Source-derived дефект неактивного пути, runtime reproduction нет.

Исходники: [src/backend/replication/raft/raft.c:73–90](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L73-L90), [src/backend/replication/raft/raft_log.c:29–123](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_log.c#L29-L123), [src/backend/replication/raft/raft.c:309–328](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L309-L328).

## Append, publication и lifecycle

Append metadata описывает WAL уже записанный или будущий; follower меняет commit cursor независимо от physical redo. Helper transport ответа follower — stub. Becoming leader рассылает heartbeats, но не вызывает PG promotion, durable term-start или fence прежнего SQL authority. Native local commit, ProcArray, redo и checkpoints остаются обычными PG путями без установленного consensus gate. Stable vote/log-before-reply, current-term proof, ordered committed-only redo, dynamic membership, data snapshot install, truncation/page repair и SQL read authority отсутствуют в области прототипа. Недостающие consumers не заменены выдуманным restart path.

Исходники: [src/backend/replication/raft/raft_rpc.c:191–240](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L191-L240), [src/backend/replication/raft/raft_rpc.c:346–389](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft_rpc.c#L346-L389), [src/backend/replication/raft/raft.c:192–216](https://github.com/Vern-AllWorks-LLC/alohadb/blob/8d19750889d8269bbeefa65627479d676b5ff115/src/backend/replication/raft/raft.c#L192-L216).

## Владение состоянием и восстановление

| Состояние и владелец | Устойчивость |допустимая регрессия | Recovery / snapshot |
| --- | --- | --- | --- |
| RaftCtl; postmaster shm | Volatile | Term/vote/commit; tick неактивен | Новый postmaster сбрасывает |
| TermMap; process private | Volatile static 64 ranges | Неподключённый record helper | Нет reconstruction |
| Native WAL/PGDATA | Обычный PG path | Нет consumer consensus wait | Native recovery без Raft certificate |

## Состояние и crash windows

Владелец и устойчивость разделены: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state и PGDATA не являются одной атомарной записью. Потеря volatile cursors допустима только при восстановлении из авторитетной истории. Таблица ниже фиксирует границы установленных выводов.

| Требование → путь | Persistence/error/restart → статус |
| --- | --- |
| RaftInit → tick |caller не найден; отсутствует |
| Stable term/vote → shared memory |reset при postmaster start; отсутствует |
| CommitCV → backend wait |broadcast без consumer; отсутствует |
| Snapshot/repair/bootstrap |не реализовано в прототипе |

## Ответы Q1–Q20

| Q | Механизм или граница |
| --- | --- |
| Q1 | Native WAL не меняется |
| Q2 | Предполагается WAL LSN index |
| Q3 | Term отдельный, volatile |
| Q4 | Shared-memory term/vote недостаточны |
| Q5 | Comments предлагают record entries; wiring неполон |
| Q6 | Term-start helper не подключён |
| Q7 | Dedicated rmgr не установлен |
| Q8 | Private map 64 ranges не восстанавливается |
| Q9 | Нет durable snapshot boundary |
| Q10 | Fallback term не доказывает prefix |
| Q11 | Нет repair lifecycle |
| Q12 | Нет admission policy |
| Q13 | Нет evidence стоимости repair |
| Q14 | Нет consensus page-persistence gate |
| Q15 | Нет data-complete installation |
| Q16 | Нет backend commit waiter |
| Q17 | Нет SQL read barrier |
| Q18 | Нет publication barrier |
| Q19 | Нет request-bound wait |
| Q20 | Leader transition без PG promotion/certification |

## Проверки и незавершённое

Fork build, runtime protocol tests и PostgreSQL cluster не запускались. Это C-прототип в PostgreSQL core: Rust/Cargo tooling к его build не относится. Runtime consensus validation сначала требует реальных initialization/response/waiter paths; текущие доказательства — symbol/build wiring и source traces. Корректность native PG вне прототипа не аудировалась.

[Краткое досье и ранее проверенные источники](README.ru.md).
