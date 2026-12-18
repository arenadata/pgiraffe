# rs-alireza/shahrah: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `ac057a6c7bf45395f33e74ff47d61486bd03ddfb`. Граница: source trace; не сертификация продукта.

PG-wire sharding proxy optional запускает реальный OpenRaft при SHAHRAH_RAFT_ID/configuration; иначе topology local file. Node::start передаёт один JSON Store как log/FSM, TCP JSON network и snapshot policy256/retain128. Commands — SetTopology(TOML)/KeyMoved(key). State содержит topology/moved sequence/notices/applied LogId/membership, не SQL/WAL. Watcher500ms публикует topology в ArcSwap и invalidates key cache.

Exact OpenRaft0.9.25, lock checksum a97014fb78acb77be3a40ac2da305f6dd3a6b243f3a908ace87d29b3972eaafd; .cargo_vcs_info SHA8815cdba2826f74e848acef361ad03f93bb1c3f8. Storage-v2 требует stable vote до return и entries на диске до LogFlushed. Adapter под write lock меняет vote/log/FSM, сериализует Durable, пишет temporary, rename, return; append затем callback. Error передаётся, но **file/directory sync нет**. Rename не power-loss durability. Memory меняется до write failure; library должна считать storage error fatal, не продолжать из assumed old state. Power-loss test не выполнен.

Restart fail-open: любой read error даёт Durable::default; decode error также unwrap_or_default. Тот же voter identity может потерять promises/log/FSM после corrupt/unreadable файла. Pristine absence и corruption не различены. Это отдельный recovery gap сверх fsync.

Snapshot содержит полный bounded Machine: applied LogId/membership/topology/retained notices. Install decode/replace/flush, не PGDATA. Adapter не сравнивает embedded last_applied/membership с supplied SnapshotMeta. Snapshot cache/counter после restart пусты, persisted Machine используется applied_state. Snapshot полон для bounded control FSM, не всей moved history: хранится максимум4096 notices. Watcher после паузы за retention повышает moved_seq, даже если часть invalidations исчезла; repair зависит от cache expiry/directory refresh, не полного event replay.

Membership реально вызывает blocking add_learner/change_membership(members,false), делегируя OpenRaft, а не заменяет массив voters вручную. Watcher останавливается при Err is_initialized, но API означает только факт initialization, не quorum/read lease/current-membership; Ok(false) ветка if-let-Err игнорирует. Partitioned proxy может продолжить last topology без fresh authority. Это не означает неверность всех local routes, но linearizable topology transitions не доказаны.

SQL native на независимых shards. Relocation требует первое consensus announcement до move, затем делает отдельные PG operations/directory CAS. После directory changes failed second announcement даёт warning: другие proxy могут использовать old cached route до expiry. Это явное degraded behavior, не atomic Raft+SQL transaction. Crash после row/directory effect до announcement требует reconciliation. Raft snapshot/learner не устанавливает rows и не разрешает prepared outcomes. SQL ReadIndex/MVCC/dedup/session migration/primary fence вне topology consensus. Exactly-once SQL из announcements не следует.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Vote / ordered entries / purge boundary | Durable JSON Store под inner RwLock | Memory mutation, temporary write, rename; file/directory sync нет; затем append callback | Любой read/decode error сбрасывает ту же identity; crash-stable vote/log contract нет |
| Topology / last_applied / membership | Machine в том же Durable JSON | Ordered batch apply, затем flush image; storage error возвращается | Сохранность зависит от файла; embedded state не проверяется отдельно против SnapshotMeta |
| Moved notices / moved_seq / proxy cache | Machine хранит4096 notices; watcher/local directory proxy | Notice append и bounded retention; watcher forget каждые500ms, повышает sequence | Пауза за retention теряет invalidations; repair зависит от expiry/refresh |
| Snapshot bytes / current snapshot cache | JSON Machine snapshot; in-memory cache/counter | Build сериализует bounded Machine; install заменяет и flush Durable | Cache/counter сбрасываются на reopen; snapshot control FSM, не PGDATA |
| Shard SQL rows / relocation directory | Независимые native PG backends | Обязательный первый Raft notice, отдельные row/directory operations, второй может warning | Atomic Raft+SQL outcome/progress нет; control snapshot не разрешает physical relocation crash |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | API indexes, не record-end LSN. |
| Q3 | Protocol term отдельно от timeline; mapping promotion отсутствует. |
| Q4 | Конкретные stores/durability описаны выше. |
| Q5 | Границы command/decision, не native WAL records. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Полный bounded control Machine snapshot с LogId/membership; fsync нет. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Native divergent-primary rewind policy в этом пути нет. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Control snapshot/learner catchup реализованы; PG shard data install вне назначения. |
| Q16 | Routing consensus/native SQL effects отдельны; relocation announcements не одна transaction. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [Cargo.lock:1140–1164](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/Cargo.lock#L1140-L1164)
- [crates/proxy/src/main.rs:263–283](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/main.rs#L263-L283)
- [crates/topology/src/node.rs:76–119](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L76-L119)
- [crates/topology/src/node.rs:147–203](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L147-L203)
- [crates/topology/src/store.rs:48–88](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L48-L88)
- [crates/topology/src/store.rs:108–165](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L108-L165)
- [crates/topology/src/store.rs:172–229](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L172-L229)
- [crates/topology/src/store.rs:245–294](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L245-L294)
- [crates/topology/src/store.rs:313–336](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L313-L336)
- [crates/proxy/src/cluster.rs:96–156](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/cluster.rs#L96-L156)
- [crates/proxy/src/relocate.rs:317–333](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/relocate.rs#L317-L333)
- [crates/proxy/src/relocate.rs:435–473](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/relocate.rs#L435-L473)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Контракт точной библиотеки

OpenRaft0.9.25: [stable vote](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L74-L79), [LogFlushed contract](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/storage/v2.rs#L108-L126), [is_initialized meaning](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/raft/mod.rs#L682-L688).


## Покрытие механизмов

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| stable vote/log | write+rename; no sync | absent power-loss persistence contract |
| restart | read/decode failure -> empty | absent fail-closed recovery |
| FSM apply | full Durable image after ordered entry loop | established normal path; durability caveat |
| membership | OpenRaft learner/change_membership calls | established delegation; not PG data admission |
| snapshot | whole bounded Machine serialized/installed | established control scope; no PG state |
| fresh route authority | is_initialized is not quorum check | absent quorum-to-SQL barrier |

## Окна crash/error

Source-derived, не runtime fault test.

| Boundary | State | Recovery / invariant |
| --- | --- | --- |
| rename → power loss | new bytes/name not explicitly synced | vote/log/FSM promise may disappear |
| corrupt/read-denied file → restart | empty Durable for same ID | previous vote/log state forgotten |
| PG directory update → second announcement error | SQL effect independent; old proxy cache remains | warning/expiry policy; no atomic result |
| watcher pause beyond4096 notices | some invalidations no longer retained | cache expiry/refresh required |
