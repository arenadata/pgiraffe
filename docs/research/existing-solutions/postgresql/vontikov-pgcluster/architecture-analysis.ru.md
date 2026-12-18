# vontikov/pgcluster: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5`. Граница: source trace; не сертификация продукта.

Sentinel использует external Stoa/etcd mutex/dictionary; PG data log там нет. Etcd adapter создаёт leased Session/Mutex; Lock ждёт прежние keys и проверяет сохранность своего key. Library предоставляет Session.Done и Mutex.IsOwner. Adapter не отдаёт session sentinel и не следит за Done, закрывает session/client лишь при общем context cancellation. Dictionary Put/Delete не защищены IsOwner transaction. Lock success подтверждает владение в тот момент, не бессрочные SQL полномочия.

checkReplica получает mutex, promote удаляет old master-info, вызывает PG Promote, ждёт окончания recovery, меняет state=Master и публикует master-info. Failed publication после promotion оставляет local primary без успешной регистрации; timeout после native promotion также означает unknown action outcome. После wait lease не перепроверяется. checkMaster проверяет только local PG Alive; пока PG жив, mutex не проверяется и PG не останавливается при external session expiry. Existing sessions/direct clients могут продолжать на old primary после получения expired lock другим sentinel. Это source schedule, не выполненный split-brain test.

Stoa теперь прочитан на exact module v0.0.0-20210510162611-811098950613, checksum h1:3nPKXarQzPWKrjWQidqbroVDUI7mNtjnFb2xcXf+V9s=. Client передаёт stable ID в TryLock/Unlock, повторяет RPC errors и ping обновляет ownership. FSM хранит locked/lockedBy/touched/payload; expiration снимает lock. Snapshot включает ownership/touched, но не payload. Module trace не доказывает все server consensus/time semantics. Upstream Git remote недоступен (authentication prompt failure); полный SHA не выдуман, evidence закреплено module checksum.

follow читает master-info, при том же host/port ничего не делает, при новом выполняет Stop → Backup → Start. В отличие от sql-raft это rebuild route при смене primary. Promote создаёт trigger и ждёт InRecovery, backup отдельный. Rebuild исправляет local divergence при авторитетном source/completion/admission, но не fence remote old primary. WAL-prefix eligibility перед mutex competition/promotion нет; external sync replication нельзя предположить без связи с candidate selection.

Устойчивые stores: external control и local PGDATA, volatile — sentinel state/masterInfo. Crash после remove master-info до promote вредит availability; после promote до publication оставляет unadvertised writable PG. Restart восстанавливает role/metadata независимо. Control snapshot не PGDATA. MVCC/SyncRep native; gateway — control HTTP, не SQL dedup/session migration. Linearizable dictionary read не даёт fresh SQL snapshot.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| Mutex ownership | External etcd Session/Mutex или Stoa client-ID mutex | Etcd lease/key acquisition; Stoa owner ID/ping/expiration | Adapter не передаёт session.Done sentinel; живой Master проверяет только PG Alive |
| master-info dictionary | External etcd KV или Stoa dictionary | Plain Put/Delete отдельно от mutex; promote удаляет и публикует info заново | Atomic lease+publication с owner guard нет; failure после promote оставляет unadvertised primary |
| Sentinel role / masterInfo | Process-local state и cache host/port | promote меняет state после InRecovery wait; follow пропускает тот же host/port | Не durable workflow; PG может promote до failed publication/timeout |
| PG data / follow generation | Local PGDATA/WAL; native trigger promotion/Backup | Master change выполняет Stop→Backup→Start | Rebuild исправляет local divergence; control snapshot не PGDATA install и не remote fence |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | Mutex/dictionary API не раскрывает replicated-log index; server representation внешняя. |
| Q3 | Protocol-epoch→PG-timeline mapping не установлен; реальные native promotion actions разобраны выше. |
| Q4 | Конкретные stores/durability описаны выше. |
| Q5 | Mutex/dictionary operations; server entry boundary недоступна. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Local protocol entry identity отсутствует; PG eligibility отдельно от mutex. |
| Q11 | Stop/Backup/Start rebuild при смене master; live old primary не fence при lease loss. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Native backup — отдельный rebuild; atomic control/data admission certificate нет. |
| Q16 | Native PG COMMIT/MVCC независимы от mutex/dictionary publication. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [internal/storage/etcd.go:34–88](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L34-L88)
- [internal/storage/etcd.go:104–138](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L104-L138)
- [internal/storage/stoa.go:28–90](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/stoa.go#L28-L90)
- [internal/sentinel/sentinel.go:267–360](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L267-L360)
- [internal/sentinel/sentinel.go:361–398](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L361-L398)
- [internal/pg/pg.go:310–365](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/pg/pg.go#L310-L365)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Покрытие механизмов

| Requirement | Implementation / recovery | Evidence status |
| --- | --- | --- |
| mutex contract | etcd lease/key check; Stoa owner ID/ping/expiration | partial; not a PG fence |
| lease-loss enforcement | checkMaster only PG Alive; no Session.Done consumer | absent in traced master path |
| promotion publication | native promote before dictionary Put | partial; crash window explicit |
| rebuild | Stop/Backup/Start on master change | established normal path |
| data eligibility | mutex acquisition without WAL prefix predicate | absent |


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| lease expires → PG Alive check | ownership исчезло, PG writable | session-loss stop в Master path нет |
| native promotion → dictionary failure | primary есть, publication failed | нужна reconciliation до вывода об отсутствии leader/action |
| master change → Stop/Backup/Start | local rebuild отдельно от control | repair local copy возможен; remote primary не fence |
