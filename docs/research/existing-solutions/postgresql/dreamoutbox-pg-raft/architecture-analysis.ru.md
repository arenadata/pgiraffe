# dreamoutbox/postgresql-raft-extension: глубокий архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; pinned commit [`0e0731eabe2f772bdf086367491f5bf04bccf6d2`](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). Разбор исходников и явно указанные проверки; границы выводов заданы ниже.

## Runtime и две истории

PG18 worker реально запускает собственный C Raft, storage callbacks, transport и role reconciler PG. Entries содержат SET_PRIMARY(node,term), не SQL/WAL. Control majority фиксирует designation; native physical streaming и SyncRep отдельно передают данные. Связь Raft leader/PG primary — current-term control command, не общий LSN/index.

```text
worker tick/RPC -> Raft core -> meta.dat/log.dat -> commit/apply PRIMARY
 -> reconciler -> sync config -> pg_promote(false) -> поздняя role check
SQL -> native execution/WAL/SyncRep/MVCC независимо от control apply
```

## State, durability и restart

| Состояние | Сохранение/порядок | Смысл recovery |
| --- | --- | --- |
| currentTerm/votedFor | temp write/fsync/rename meta.dat | Save запрашивается до vote, но результат callback игнорируется. |
| control log | Whole-log replacement log.dat | Сначала memory, затем save; failed callback не запрещает success. |
| commitIndex/lastApplied/PRIMARY | Memory core/glue | Recovered log сам не означает applied SQL или известный committed prefix; нужны protocol/authority checks. |
| PG data/timeline | Native PGDATA/WAL | Control restore не исправляет relation pages и не удостоверяет acknowledged WAL. |
| status.json | Проекция наблюдаемости | Не safety certificate и не database snapshot. |

Storage возвращает write/fsync/rename errors, glue логирует их, но `persist_meta/persist_log` приводят результат к void. `fsync_dir` игнорирует fsync error. При corrupt/load-failed state glue предупреждает и восстанавливает initial/empty values вместо исключения старого voter identity. Restart может забыть выданный vote; durable-before-response Figure 2 из имён методов не следует. [persistence/apply contract](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L159-L187); [startup restore](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L435-L481); [file replacement](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/storage.c#L94-L158)

## Election, append, commit и apply

Campaign повышает term/self-vote, запрашивает save и рассылает votes. Freshness term-first; current-term commit проверяет term точного индекса. Glue предлагает current-term PRIMARY до promotion, косвенно фиксируя прежний control prefix. Это положительные механизмы, но не сертификат PG WAL и не решение persistence errors. [campaign](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L298-L335); [current-term commitment](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L390-L417); [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740)

Append проверяет predecessor и меняет conflict suffix. Commit bound и match берутся по **всей local tail**, не matched end запроса. Harness воспроизвёл apply/report divergent suffix для короткого запроса. Но native sender заполняет batch до лимита и первоначально проверяет собственную вершину: искусственный empty-request harness **не доказывает достижимость именно такого пакета из native sender или потерю SQL**. Установлено нарушение receiver contract; для distributed schedule нужны sender/probe/batch interleavings. [follower AppendEntries](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L704-L782); [sender/leader initialization](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L222-L295)

Successful response монотонно двигает match/next и contact time. Apply повышает lastApplied до void callback. Callback публикует PRIMARY metadata, не выполняет PG redo/SQL. Control cursor не удостоверяет завершение PG action. [persistence/apply contract](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L159-L187); [response processing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L785-L830)

## Data eligibility и разрешение обслуживания

Vote eligibility сообщает native primary flush и standby received/flushed/replay positions по mode. Comparator предпочитает больший численный TLI; при равном TLI существующий primary выигрывает у standby независимо от LSN; одинаковые роли сравниваются по LSN. Это policy, не ancestry/containment proof. TLI number не равен Raft term или branch identity. [data eligibility](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/wal_position.c#L6-L24); [native WAL positions](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L302-L340)

Reconciler проверяет recent control quorum contact, при expiry делает step-down/fence, предлагает PRIMARY один раз за term и ждёт его apply. На standby он настраивает sync names и вызывает `pg_promote(false)`, чтобы worker продолжал protocol progress во время startup promotion. Ошибка config даёт WARNING, но promotion продолжается; settings могут повторяться позже. Намерение «не открываться async до sync config» не обеспечено всеми error paths. [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740); [configuration/promotion](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c#L168-L246)

Default fence пишет read-only managed config и отправляет postmaster SIGINT. Success означает отправку сигнала, не подтверждённое завершение shutdown. Optional read-only mode меняет default GUC и завершает client backends. Отличаются existing transactions, timing и privileged/direct-client assumptions. Local fenced flag выставляется до action; failures требуют observation/retry. Зависший worker/host задерживает expiry handling. [physical fencing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/fence.c#L17-L113); [lease/promotion reconciler](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L740)

Native SyncRep обычно ждёт до ProcArray removal, но отменяется/обходится. Standby может publish раньше этого wait, а local restart — показать локально committed WAL. См. [выполненный PG baseline](../experiments/native-syncrep-boundaries.ru.md). Сам SET_PRIMARY не добавляет SQL generation token, data replay gate или §8 SQL read authority.

## Membership, rejoin и клиент

Core peers — фиксированный configured identity list. Dynamic joint/learner/InstallSnapshot engine не установлен; вместо полного compaction/install log растёт. Rejoin выполняется отдельным offline pg_rewind/basebackup operational path. Он может исправлять PG files, но нельзя подменять donor-ом control voter identity/term или сбрасывать их при load error. Control files, native backup и membership — разные контракты.

Shutdown обрывает sockets/transactions; потерянный COMMIT response оставляет unknown outcome. Общей SQL serial/result dedup нет. Отправка stop signal, PG readiness, control decision и SQL success — разные события.

## Проверки, сценарии и Q

Сохранены прежние upstream simulation и [harness двух случаев](boundary-test.c)/[вывод](boundary-test.log): ignored persistence и short-request tail. Это не PG18 failover experiment. Новая сборка extension/испытание power loss не выполнялись. Следующие различающие schedules: failed save/voter reopen, ограниченный batch с divergent оставшимся suffix, failed sync config перед promotion, restart локально committed WAL и paused-worker fencing.

**Q4/Q8/Q9:** отдельные control stores, существенны reset при load и неполный snapshot lifecycle. **Q10:** native TLI/LSN comparator не доказывает PG prefix. **Q11/Q13/Q15:** rewind/basebackup — отдельная physical recovery/admission. **Q16/Q17:** SQL visibility/replay native. **Q20:** current-term PRIMARY удостоверяет control state, не inherited PG WAL. Q1–Q3/Q5–Q7 про native entries и Q18/Q19 про publication-prefix/standby-lock этой системой не реализованы. Архитектурная цепочка раскрыта; deployment safety не удостоверена.


## Ответы на отдельные вопросы Q1–Q20

Таблица уточняет применимость к native-WAL проекту PGiraffe; доказательства и ограничения приведены выше.

| Вопрос | Механизм / граница |
| --- | --- |
| Q1 | Consensus не меняет native WAL headers; объект согласования — control metadata. |
| Q2 | Control log indexes отдельны от native record-end LSN; общего position mapping нет. |
| Q3 | Control terms не PostgreSQL timelines; единая branch identity из них не следует. |
| Q4 | Отдельные meta.dat/log.dat callbacks есть; ignored errors/reset-on-load-error ослабляют stable-state contract. |
| Q5 | Entry соответствует control command, не одному native WAL record. |
| Q6 | Current-term SET_PRIMARY применяется до promotion; это не native WAL term-start record. |
| Q7 | RM_RAFT_ID/native consensus WAL resource manager в проверенном пути нет. |
| Q8 | Отдельные control log indexes/terms; native term-to-WAL-position reconstruction нет. |
| Q9 | Полного snapshot/compaction install lifecycle нет; fixed peers/volatile designation отдельно от PG checkpoints. |
| Q10 | Control predecessor отдельно; whole-tail ACK/commit gap локально воспроизведён. TLI/LSN ranking не ancestry proof. |
| Q11 | Offline rewind/basebackup rejoin есть; term/vote сохраняются отдельно, fence signal не confirmed stop. |
| Q12 | Измеренной границы native speculative WAL/pages/checkpoint divergence нет. |
| Q13 | Rewind-versus-rebuild crossover не измерен; physical repair отдельна от control recovery. |
| Q14 | Native PG может сохранять speculative changes; page-persistence exclusion не добавлен. |
| Q15 | Native backup/remaining WAL bootstrap operational, не Raft state-complete snapshot/learner protocol. |
| Q16 | Native SyncRep/MVCC независимы от SET_PRIMARY; failed sync configuration может не остановить promotion. |
| Q17 | SQL ReadIndex-to-MVCC snapshot/replay barrier этот control path не реализует. |
| Q18 | SQL publication-gap/complete-prefix fresh-read mechanism не добавлен. |
| Q19 | Протокола SQL ReadIndex wait, заблокированного собственным standby lock, нет. |
| Q20 | Current-term PRIMARY косвенно commit control prefix, не PG WAL; numeric TLI/role/LSN preference не доказывает acknowledged history. |
