# GeryonProxy/geryon: глубокий архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; pinned commit [`b789fa81a9f316b2398701a32925ed1ea27e0356`](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Разбор исходников и явно указанные проверки; границы выводов заданы ниже.

## Область и журналы

Это реально подключённый собственный Go Raft для конфигурации proxy, не репликация физического WAL или SQL PostgreSQL. Через Coordinator согласуются pool/user/backend/cache commands. Native WAL, MVCC, sync replication, checkpoints, promotion и исход SQL-транзакции принадлежат отдельным backend PG. Commit proxy command не удостоверяет префикс PG WAL.

```text
control API -> Coordinator -> Node.Propose -> local Raft WAL + peer messages
 -> quorum commitIndex -> applyCh -> proxy FSM -> configuration callbacks
SQL -> выбранный backend PostgreSQL -> независимые native PG WAL/MVCC
```

## Состояние и восстановление

| Состояние | Владелец и сохранение | Результат reopen |
| --- | --- | --- |
| term, vote, role, peer progress | Atomics/maps Node; constructor задаёт follower, пустой vote, term zero | Обещания предыдущего процесса забываются. |
| consensus entries | JSON WAL с CRC; Append делает writer flush и file.Sync | Обычная запись сохраняется, но conflict replacement меняет только память и дописывает второй вариант индекса. |
| commit/applied cursors | Atomics Node | Constructor не восстанавливает их по log/snapshot boundary. |
| materialized metadata | FSM и gzip snapshot | Constructor восстанавливает image; при Restore error продолжает. Возвращает snapshot index/term, но не lastApplied/commitIndex. |
| PG data | Отдельные backend PG/PGDATA | Атомарной связи с proxy log/snapshot нет. |

Код: [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259); [WAL reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go#L115-L153); [WAL append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/wal.go#L189-L237); [snapshot file](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/snapshot.go#L57-L111). CRC обнаруживает часть повреждений, но не сохраняет голос и не создаёт атомарный переход snapshot/WAL generation.

## Normal path, ошибки и асинхронность

1. `proposeToRaft` преобразует command. `Node.Propose` проверяет роль, создаёт `(term,index)`, дописывает memory и WAL. При WAL error возвращает ошибку после изменения памяти; при успехе запускает replication и возвращает index. Coordinator сразу сообщает success: commit/FSM completion здесь не ожидаются. [proposal](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L898-L930); [coordinator response](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L470-L484)
2. Follower проверяет term/predecessor, меняет suffix в памяти, пишет entries и обновляет commitment. WAL error только логируется: success и commit handling продолжаются. Commit bound и response index берутся по всей локальной вершине, включая непроверенный коротким запросом suffix. [follower append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555); [in-memory suffix replacement](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L840-L875)
3. Leader вычисляет majority по match positions и проверяет current term **точного кандидата на commit** — нужное условие §5.4.2. Оно не компенсирует завышенный follower match или volatile vote. [commit/role](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L663)
4. Между lastApplied и commitIndex entries ставятся в канал; переполненный канал их отбрасывает. При JSON decode failure выполняется continue до lastApplied.Store; FSM.Apply failure логируется, после чего lastApplied повышается. Поздняя applied entry может провести cursor за failed/malformed work; это не сертификат успешного effect. Это не автоматически допустимый детерминированный отказ команды: согласованного durable outcome/result контракта нет. [apply queue](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1099-L1122); [apply](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L981-L998)
5. Role/term/vote меняются в памяти. Запоздалый granted response старого term может учитываться в новой candidacy: проверяется только больший term, равенство election term не требуется. Constructor не восстанавливает голос. [vote handlers](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L440-L502); [commit/role](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L663); [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259)

## Conflict repair и snapshots

При conflict `logEntries` обрезается в памяти и replacement дописывается в WAL. Старый persistent suffix не удаляется. Reopen читает обе версии одного индекса. Snapshot отдельно сохраняет FSM, обновляет координаты и чистит WAL. Метод сохранения делает прямой create/write файла без атомарного synced переключения generation. Install сначала сохраняет snapshot, затем Restore, lastApplied, anchor и truncate WAL. Ошибка Restore оставляет новый файл при старом runtime state; restart пытается загрузить этот файл и продолжает при ошибке восстановления. [in-memory suffix replacement](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L840-L875); [follower append](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555); [snapshot create/install](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1003-L1089); [snapshot file](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/snapshot.go#L57-L111); [constructor/reopen](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L192-L259)

У `InstallSnapshotRequest` есть offset/done, но handler сразу строит и устанавливает snapshot из Data этого запроса, без автомата сборки chunks. Peer addresses задаются constructor; effective/joint membership в этих snapshots не сериализован. Это не полный membership/install protocol §§6–7. См. `handleInstallSnapshot`: [snapshot receiver](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L1125-L1180).

## Выполненные проверки

Три теста запущены на фактическом pinned package через внешний Go overlay; **Go 1.26.2** загружен в research cache. Upstream files не изменены; PG и server listener не запускались.

| Сценарий | Наблюдение | Требование |
| --- | --- | --- |
| Vote A в term7; close/reopen того же каталога; vote B в term7 | Оба голоса выданы, reopen начинает term zero | Durable term/vote до ответа, Figure 2; обещание необходимо Election Safety. |
| Локальный index2/term3; empty AppendEntries term4 совпадает только до index1 и сообщает commit2 | Index2/term3 committed и передан в apply queue | Commitment ограничен доказанным префиксом; divergent command нельзя передавать FSM. |
| Сохранить term1/index2, заменить в памяти на term2/index2, reopen | В памяти две entries, после reopen три, с обеими версиями index2 | Замена принятой истории должна переживать restart. |

[Harness](geryon_boundary_test.go), [вывод](geryon-boundary.log). PASS здесь намеренно подтверждает описанное проблемное поведение. Это локальные protocol/storage checks, не distributed SQL loss и не power loss. Команда: `GOTOOLCHAIN=go1.26.2 go test -overlay=<external JSON> ./internal/raft -run '^TestPGiraffe' -count=1 -timeout=40s -v`; результат package 0.014 s.

## Клиент, чтения и Q1–Q20

Принятие proposal, quorum durability и applied configuration — разные контракты. Потеря local-only successful proposal может изменить routing, но сама по себе не доказывает потерю backend SQL transaction. External callbacks/PG effects требуют idempotent reconciliation сверх FSM snapshot. Этот consensus не даёт SQL read barrier, transaction identity/result dedup или lease PG primary.

**Q4:** отдельный metadata WAL не сохраняет все voting state. **Q8–Q10:** reconstruction не сохраняет conflict replacement; snapshot coordinates сами не исправляют duplicate history. **Q11/Q13–Q15:** proxy snapshot не заменяет PG repair/bootstrap. **Q16/Q17:** native SQL publication не меняется; metadata apply не создаёт PG commit gate. **Q18–Q20:** SQL publication order, standby locks и inherited WAL certification находятся вне этого data path. Это не опровержение control-plane архитектуры как класса.

Полное распределённое расписание, resource bounds, все snapshot corruption paths и recovery внешних callbacks не проверены. Установлены архитектура и конкретные локальные контрпримеры; заключения о корректности всего продукта нет.


## Ответы на отдельные вопросы Q1–Q20

Таблица уточняет применимость к native-WAL проекту PGiraffe; доказательства и ограничения приведены выше.

| Вопрос | Механизм / граница |
| --- | --- |
| Q1 | Consensus не меняет native WAL headers; объект согласования — control metadata. |
| Q2 | Control log indexes отдельны от native record-end LSN; общего position mapping нет. |
| Q3 | Control terms не PostgreSQL timelines; единая branch identity из них не следует. |
| Q4 | CRC-framed fsynced metadata WAL есть; term/vote/progress volatile. |
| Q5 | Entry соответствует control command, не одному native WAL record. |
| Q6 | Native term-start WAL record нет; control leader authority проверяется отдельно. |
| Q7 | RM_RAFT_ID/native consensus WAL resource manager в проверенном пути нет. |
| Q8 | Native term-to-WAL-position map и его rebuild procedure нет. |
| Q9 | Proxy FSM snapshot есть, но reopen cursors/history replacement/atomic generation неполны; native checkpoint certificate нет. |
| Q10 | Control entry identity не доказывает PG WAL prefix или timeline ancestry. |
| Q11 | Proxy control log не предоставляет native former-primary stop/rewind policy. |
| Q12 | Измеренной границы native speculative WAL/pages/checkpoint divergence нет. |
| Q13 | Rewind-versus-rebuild crossover не измерен; physical repair отдельна от control recovery. |
| Q14 | Native PG может сохранять speculative changes; page-persistence exclusion не добавлен. |
| Q15 | Proxy snapshot/config recovery отдельна от PGDATA backup/remaining WAL/data-voter admission. |
| Q16 | Configuration apply может drop/fail при продвижении lastApplied; native SQL COMMIT/MVCC не ограничивает. |
| Q17 | SQL ReadIndex-to-MVCC snapshot/replay barrier этот control path не реализует. |
| Q18 | SQL publication-gap/complete-prefix fresh-read mechanism не добавлен. |
| Q19 | Протокола SQL ReadIndex wait, заблокированного собственным standby lock, нет. |
| Q20 | Candidate-index current-term commit test есть для control entries; volatile votes/overclaimed matches существенны, PG WAL certificate не возникает. |
