# ArturMarekNowak/RaftWithPostgresAsStore: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `15c76f2c51959d05bceaa641acccdbff7d26c2b2`. Граница: source trace; не сертификация продукта.

ConfigureRaft создаёт HashiCorp Raft1.7.3 с одним PostgresAccessor как LogStore/StableStore/FSM/SnapshotStore. Каждый service process использует local PG через GORM; WAL сохраняет локальные таблицы Raft, не является consensus payload. Startup вызывает singleton BootstrapCluster и игнорирует future; NewRaft errors логируются без надёжной остановки дальнейшего использования. Это не протокол multi-member joining/rejoin.

Контракт точной dependency показывает действующий разрыв: requestVote читает LastVoteTerm/LastVoteCand, persistVote сохраняет term и arbitrary candidate address bytes до Granted. Adapter Set превращает любой byte slice в uint64: теряет байты после восьмого, panic при длине меньше восьми. Get вызывает PutUint64 на пустом slice и panic для сохранённого значения. Это нарушает identity round-trip реального vote path. SetUint64 игнорирует SQL errors и возвращает nil, который библиотека считает успешной persistence.

StoreLogs передаёт Create errors, DeleteRange panic: conflict replacement/compaction не реализованы. FirstIndex/LastIndex при RowsAffected0 смешивают SQL error и пустой log. FSM Apply игнорирует update/create errors и возвращает nil без atomic effect/applied record. Default GORM transactions не объединяют независимые вызовы в полный Raft/FSM transaction. PG sync settings не закреплены.

Snapshot/Create/Open/Restore panic: existing-state restore и periodic compaction не поддержаны независимо от выборов. Crash после application write до callback completion не имеет durable result ledger. Upsert ограничивает повтор этого map operation, но не даёт exactly-once произвольного SQL. Direct reads читают local rows без quorum/apply proof. Native recovery сохраняет local tables согласно настройкам, но не исправляет encoding/authority и не переносит sessions.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| term / last-vote term / candidate | GORM StableLog rows через PostgresAccessor | SetUint64 игнорирует SQL errors; Set bytes→uint64; Get пишет в empty slice | Реальный HashiCorp vote path допускает truncation/panic; return не durable promise |
| Raft entries | GORM Log rows | StoreLogs передаёт Create errors; First/Last смешивают error/empty; DeleteRange panic | Suffix deletion/compaction не реализованы; PG recovery не исправляет encoding adapter |
| FSM key/value rows | GORM Fsm rows | Apply update/create игнорирует SQL errors; effect/progress transaction нет | Upsert не exactly-once; durable saved client outcome нет |
| Snapshots | Snapshot table metadata/List есть, Create/Open/Snapshot/Restore panic | Полного writer/reader/FSM restore нет | Snapshot catch-up/database-state install не реализованы |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| Figure2 vote | Set truncates candidate bytes; Get panic; errors swallowed | рабочий контракт отсутствует |
| matching suffix | library DeleteRange invokes panic | отсутствует |
| effect/progress | FSM ignores SQL error; no atomic ledger | отсутствует |
| §7 snapshot | Create/Open/Restore/Snapshot panic | отсутствует |
| §8 reads | GetValue local SQL without authority barrier | барьер отсутствует |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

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
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Native divergent-primary rewind policy в этом пути нет. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Полный data install отсутствует/недоступен, как указано выше. |
| Q16 | Effect/progress связаны только в явно разобранном пути; MVCC отдельно. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [setup/raft.go:13–40](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go#L13-L40)
- [internal/database/postgres_accessor.go:49–113](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L49-L113)
- [internal/database/postgres_accessor.go:127–174](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L127-L174)
- [internal/database/postgres_accessor.go:176–215](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L176-L215)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Контракт точной библиотеки

HashiCorp Raft1.7.3 = `c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe`: [vote load/grant](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L1686-L1734), [persistVote/setCurrentTerm](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L2130-L2146), [suffix delete/store](https://github.com/hashicorp/raft/blob/c0dc6a0b2c7e889f31e5ab2f7ed90ceb159acffe/raft.go#L1525-L1550).


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| stable SQL failure → nil | library видит успех failed write | vote promise может забыться; error скрыта |
| stored candidate → Get | candidate как uint64; empty destination | restart/vote read может panic; recovery не реализован |
| FSM write → ignored error | success возвращён без checked effect | atomic result/progress ledger нет; retry частичен |
