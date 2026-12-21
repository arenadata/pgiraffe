# sealdb/metatroni: Архитектурный разбор

[English](architecture-analysis.md) | Русский

Source: `46b39a64a23dff843337632d52b87d3cbc078d88`; review 2026-12-18. Ограниченный source analysis; upstream не изменён.

## PG fork и существенное отличие

Embedded adapter создаёт PySyncObj KV/CAS/TTL DCS с journal/dump/dynamic membership. PG — physical streaming; non-PG engines исключены. Control witness не хранит данные. requirements.txt также оставляет диапазон PySyncObj; allowed-minimum vote experiment в [Patroni analysis](../patroni-raft/architecture-analysis.ru.md) — библиотечная граница, не тест deployed Metatroni. [1](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148)

Source diff quorum.py установил отсутствие quorum_catchup_required, _stricter_sync и __handle_quorum_catchup нового pinned Patroni. Здесь старые subset reconciliation/add/remove/replication-factor ordering; sync_update не требует специального restart из-за ужесточения непустого rule. HA запускает старый resolver и version-CAS /sync. Новый catch-up proof нельзя переносить по ancestry. [2](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)[3](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L1010)

Условный переход для проверки: ANY1(B,C) подтвердил WAL только на B; ужесточение ANY2(B,C), пока C отстаёт. Установка rule сама не делает старый WAL durable на C. Снижение election interrogation до flush-mark catch-up может допустить C без B. Это source-derived proof obligation, не воспроизведённая потеря: точные sync-confirmed state/caller iteration должны позволять schedule. Diff доказывает отсутствие нового explicit guard, не всех возможных защит. [2](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)

Control restart восстанавливает journal/dump; PG restart/rejoin использует native history. Stop/watchdog/rewind требуют успешных локальных действий после DCS decision. Snapshot не PG backup, native visibility не DCS apply, lost COMMIT reply неизвестен. Build/runtime/PG tests не запускались; полный PG ha.py/rewind delta частичен. Tests нового Patroni не выдаются за tests fork.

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

1. [`patroni/dcs/raft.py:126–148`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148)
2. [`patroni/quorum.py:200–280`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/quorum.py#L200-L280)
3. [`patroni/ha.py:931–1010`](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L1010)
