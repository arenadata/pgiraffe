# patroni/patroni: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## Data eligibility отдельно от DCS election

Optional Raft DCS — PySyncObj TTL/CAS map. Владелец leader key, PySyncObj leader и PG primary различаются. /sync CAS фиксирует candidate policy; SQL использует native physical streaming. Witness может голосовать без WAL. [1](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L199)

`QuorumStateResolver` моделирует PG (S,n) и DCS (V,q). Инвариант учитывает leader identities и требует пересечения election interrogation с каждым допустимым ACK set; это не обязательно majority всех PG. Повышение n предшествует снижению q; повышение q — снижению n. Расширение непустого set сначала добавляет election voters, затем PG ACK choices; сужение сначала удаляет ACK choices. Empty edges меняют порядок. Nonsteady subset states восстанавливают interrupted transition. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)

Более строгий PG rule не копирует старый acknowledged WAL задним числом. `quorum_catchup_required` проверяет `max(old_n−|old_S−new_S|,0)<new_n`. Строгий sync update выдаёт restart до q relaxation; SyncHandler фиксирует flush mark, сбрасывает readiness, ждёт нужный physical feedback и держит catch-up pending, пока DCS не отражает новую гарантию. HA перечитывает PG после restart, ограничивает время loop, использует version CAS /sync и выходит при timeout/CAS failure. Strict сохраняет прежних eligible voters либо blocking placeholder; nonstrict может сознательно стать async. [2](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)[3](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L240-L515)[4](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115)

## Зависимость — существенная граница доказательства

requirements.txt разрешает PySyncObj >=0.3.8 без exact lock. Загружен и проверен разрешённый минимум 0.3.8, не предполагаемая deployed version. Constructor ставит currentTerm=0/votedFor=None; request_vote меняет память и отвечает без сохранения этих полей в journal. Journal хранит command/index/term и отложенные commit-index metadata. Application snapshot исключает constructor-owned fields. Leader commit loop считает replicated entries без Figure 8 current-term condition. Эти выводы относятся к точному артефакту, не автоматически ко всем новым releases. [5](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/requirements.txt#L1-L18)

Изолированный source harness выполнен: vote за B term7; C в том же процессе отказано; destroy/reopen того же настоящего journal; currentTerm=0; C получает vote term7. Capturing Transport заменяет сеть, но не библиотечный handler/file journal. Установлена потеря stable vote при реконструкции объекта/процесса — нарушение stable-term/vote Figure 2 в разрешённой версии зависимости. Это не Patroni cluster split-brain и не power-loss test. SHA256 архива: b1762334f51b77b8e2b072c8d2ee30a6552ce800f2e88a2a5fe311dc8a98832a. Harness во внешнем `deep-2026-12-17/ha-tests/pysyncobj_restart_vote.py`.

## Failure/restart/client

Успех lock renewal разрешает watchdog keepalive. Demotion различает immediate/fast/offline stop; native rewind/basebackup исправляет бывший primary. DCS snapshot не устанавливает PGDATA. Остановленный/paused agent выполнит demotion лишь после возобновления; hardware watchdog/routing — предположения deployment. Прямое старое соединение не отзывается CAS на другом узле. Async, session synchronous_commit и cancellation sync wait ослабляют data guarantees независимо от DCS. SQL ReadIndex и durable request-result dedup отсутствуют в control FSM. [6](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1985)[7](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L427-L478)

Запущены 19 pinned авторских test_quorum.py, все проходят, включая interrupted transitions. Это проверка unit cases, не всей системы. Membership/snapshots всех разрешённых новых PySyncObj, whole-host fencing и сквозные PG schedules остаются неполными.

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

1. [`patroni/dcs/raft.py:135–199`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L199)
2. [`patroni/quorum.py:37–194`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L37-L194)
3. [`patroni/quorum.py:240–515`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/quorum.py#L240-L515)
4. [`patroni/ha.py:1039–1115`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1039-L1115)
5. [`requirements.txt:1–18`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/requirements.txt#L1-L18)
6. [`patroni/ha.py:1904–1985`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/ha.py#L1904-L1985)
7. [`patroni/postgresql/sync.py:427–478`](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/postgresql/sync.py#L427-L478)

Точный source разрешённого минимума (файлы архива совпадают с tag): [initialization](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L155-L174), [vote handler](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L798-L827), [commit loop](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L576-L589), [journal](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/journal.py#L196-L252), [dump/reload](https://github.com/bakwc/PySyncObj/blob/296a54db38d47d66c1d13527e98be19f291292d5/pysyncobj/syncobj.py#L1300-L1358).


[Portable harness allowed-floor, source hashes и порядок повторного запуска](experiments/README.ru.md).
