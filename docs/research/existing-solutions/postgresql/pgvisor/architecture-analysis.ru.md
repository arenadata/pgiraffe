# dreamoutbox/pgvisor: глубокий архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; pinned commit [`7e335d2629ff40e967c26350bab9c906e88c2ac5`](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Разбор исходников и явно указанные проверки; границы выводов заданы ниже.

## Реальные полномочия и доступные Raft components

Активный sidecar запускает `spawn_election_monitor`, не OpenRaft runtime. Поиск executable construction, `Raft::new`, `client_write`, exports/consumers устанавливает: adapters OpenRaft 0.9.25 и `FailoverOrchestrator` — отдельные неиспользуемые компоненты этой ревизии. Их unit-test lease не управляет действующим monitor. [actual startup](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/main.rs#L394-L400); [separate orchestrator](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/orchestrator.rs#L77-L120)

```text
HTTP status peers -> локальные reachable IDs -> пять misses -> min-ID promote
process supervisor -> native PG streaming/restore/reclone
proxy HTTP monitor -> routing topology + restore_epoch -> backend pool
не подключены: OpenRaft types / log store / FSM / orchestrator
```

Для проверенного executable вопрос закрыт: PG authority задаётся собственным polling/election механизмом, не Figure 2 Raft. Это не означает отсутствия всех storage components.

## Состояние и durability

| Состояние | Активный владелец | Устойчивость и значение |
| --- | --- | --- |
| role/config, misses, reachable IDs | Sidecar locks/election loop | Process-local observations; persistent exclusive vote/accepted-history comparison здесь нет. |
| PG history | Native primary/standby WAL/PGDATA | Обычная physical replication/recovery; replay не ограничен Raft commitIndex. |
| restore/rejoin generation | Control workflow; proxy restore_epoch | Инвалидация pool отличает generation, не даёт quorum certificate. |
| optional log/vote/FSM | Доступные OpenRaft adapters | Не участвуют в active election; FSM file sync+rename без directory fsync в этом методе. |

Optional adapter меняет memory, затем сохраняет control metadata; errors возвращаются как storage errors. Snapshot содержит nodes/roles/KV/membership, не PG pages. Это свойства компонентов, не гарантии работающего кластера. [FSM persistence](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/state_machine.rs#L110-L133); [unused adapter apply](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L279-L308); [routing/restore epoch](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/main.rs#L286-L339)

## Election, promotion и fencing

Standby опрашивает `/control/status`, считает уникальные running/restoring IDs, сбрасывает misses при обнаружении leader. После пяти misses и reachable threshold узел с минимальным ID вызывает supervisor promote и меняет local role/config. Term/last-entry freshness/durable vote эти наблюдения не сопровождают. Асимметричные status views могут дать разные минимумы; HTTP reachability не делает решения исключительными. Это выведенный сценарий, не воспроизведённый split brain. [active election](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L169-L245)

Leader ищет другого работающего leader и fences себя при обнаружении. Это реакция на overlap, не доказательство stop-before-promote при взаимной недоступности partitions. `fence()` сначала ставит fenced status, затем immediate pg_ctl stop либо child.kill. Некоторые результаты kill/wait игнорируются; после очистки child_pid возвращается Ok. Записанный status сам по себе не доказывает physical isolation при всех ошибках stop. [competing-leader reaction](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L125-L160); [fencing](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L311-L367)

Fenced node находит HTTP leader и вызывает `resync_from_primary`: stop/clear/reclone через pg_basebackup, conninfo, запуск standby. Это physical state replacement, не Raft InstallSnapshot/learner membership. Crash/retry в destructive reclone/promotion требует согласования физического состояния и workflow generation. Пути есть, но failure campaign не выполнялся. [auto-rejoin](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L55-L94); [physical reclone](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L993-L1076)

## Клиент: существенный неверный вывод

Proxy классифицирует SQL для выбора Leader/Standby и отправляет bytes. При write_all error он берёт новый backend и повторяет запрос. При EOF/read error повторяет, если **клиенту ещё не передано ни одного response byte** — включая leader-routed writes. Request identity, поиск исхода или idempotence check этот retry не ограничивают. [query send/retry](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/session.rs#L253-L340); [lost-response retry](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/session.rs#L343-L403)

Достижимый сценарий: autocommit `INSERT` либо `UPDATE balance=balance+1` завершился; ответ потерян до передачи bytes клиенту; выбранный новый backend сохраняет этот commit; запрос выполняется повторно. Нет ответа не означает нет эффекта (§8). Путь независимо проверен вторым исследователем по коду; network/PG duplicate-effect experiment не запускался. Частичная ошибка записи запроса тоже оставляет неизвестный server receipt. Read/write splitting отдельно не обеспечивает fresh-read barrier standby.

## Crash windows и связь с Raft/PGiraffe

| Граница | Следствие/необходимый контракт |
| --- | --- |
| PG promotion и публикация status | Роль PG может смениться до успешной публикации; нужна сверка реальной роли, не доверие строке leader. |
| Fenced flag и process death | Failed kill/stop может оставить writable процесс. |
| SQL commit и response | Blind retry дублирует effect; без durable dedup исход должен оставаться неизвестным. |
| Reclone и restart | PGDATA/conninfo должны принадлежать распознаваемой generation; metadata snapshot недостаточен. |
| Optional FSM rename и crash | Нет гарантии directory publication, но inactive adapter не задаёт safety active election. |

Stable votes, matched-prefix quorum и current-term commit Figure 2 **не реализованы active election**. Из dependency не следуют membership §6 и InstallSnapshot §7. Lost-response retry §8 относится непосредственно к работающему proxy. **Q4/Q8–Q10:** metadata adapters не связаны с election history. **Q11/Q13/Q15:** native reclone реален, crash-safe composition отдельна. **Q16/Q17:** SQL/MVCC штатные, data replay/read gate нет. **Q18–Q20:** routing/pool-draining не доказывают publication order, standby-lock progress или inherited WAL. Q1–Q3/Q5–Q7 о native-WAL representation здесь неприменимы.

Основание — static build/call/normal/error/rejoin trace. Rust build/PgVisor cluster не запускались: operational Raft wiring отсутствует по коду, а воспроизведение proxy retry требует отдельной сборки и instrumentation. Вывод об отсутствии wiring не основан просто на отсутствии Cargo.

## Независимая перепроверка: потеря связи и destructive rejoin

Ветка действующего leader ищет только другого наблюдаемого running leader; уменьшение reachable set ниже majority само не вызывает self-fence. Поэтому standby threshold не исключает overlap с изолированным старым primary. Это source-level разрыв authority, не выполненный two-primary test. [Leader branch](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L125-L160).

`resync_from_primary` ставит Restoring, игнорирует результат `stop()`, затем переходит к clear/reclone. После успешной проверки доступности primary удаляются children старого PGDATA с игнорированием remove errors. Подтверждённая остановка не является обязательным условием destructive replacement в этой цепочке. Failed stop — более конкретный пробел, чем общий interrupted install выше; разрушительный тест не запускался. [Stop/clear](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L993-L1064).


## Ответы на отдельные вопросы Q1–Q20

Таблица уточняет применимость к native-WAL проекту PGiraffe; доказательства и ограничения приведены выше.

| Вопрос | Механизм / граница |
| --- | --- |
| Q1 | Active polling election не меняет native WAL headers; доступные Raft adapters не являются authority path. |
| Q2 | Active authority не имеет Raft index/native LSN mapping; promotion определяется reachable IDs/misses. |
| Q3 | Active election не хранит durable Raft term; PG timelines native. |
| Q4 | Active role/misses — process state; PGDATA durable. Optional Raft stores не дают active durable votes. |
| Q5 | Active data-consensus entries нет; optional adapters не устанавливают native WAL entry boundaries. |
| Q6 | Current-term native WAL certification нет; active min-ID election/promotion — отдельный protocol. |
| Q7 | RM_RAFT_ID/native consensus WAL resource manager в проверенном пути нет. |
| Q8 | Native term-to-WAL-position map и его rebuild procedure нет. |
| Q9 | Restore epoch invalidates pools, не native checkpoint/consensus certificate; optional FSM snapshots неактивны. |
| Q10 | Control entry identity не доказывает PG WAL prefix или timeline ancestry. |
| Q11 | Fenced node reclone через basebackup; stop/clear errors не полностью enforced, safe destructive repair не установлена. |
| Q12 | Измеренной границы native speculative WAL/pages/checkpoint divergence нет. |
| Q13 | Rewind-versus-rebuild crossover не измерен; physical repair отдельна от control recovery. |
| Q14 | Native PG может сохранять speculative changes; page-persistence exclusion не добавлен. |
| Q15 | Physical reclone есть вне InstallSnapshot; interrupted generation/conninfo/verified stop требуют проверки. |
| Q16 | Native COMMIT/MVCC отдельны; zero client bytes вызывает retry writes, создавая duplicate-effect risk при lost reply. |
| Q17 | SQL ReadIndex-to-MVCC snapshot/replay barrier этот control path не реализует. |
| Q18 | SQL publication-gap/complete-prefix fresh-read mechanism не добавлен. |
| Q19 | Протокола SQL ReadIndex wait, заблокированного собственным standby lock, нет. |
| Q20 | Reachability/min-ID/reactive overlap handling не удостоверяют inherited WAL и stop old primary до promotion. |
