# ssudarshaniitb/protectdb

[English](README.md) | Русский

Углублённая проверка: в закреплённом дереве отсутствуют обязательные header/implementation Raft ledger. Порядок worker calls показывает намерение атомарности; реализация атомарности по доступным исходникам не устанавливается. См. архитектурный разбор.

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`ab4f19d541955bc98aa0a7e36d20948d4ea32bc7`](https://github.com/ssudarshaniitb/protectdb/tree/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ssudarshaniitb--protectdb`. Исходники проекта не изменялись.

## Архитектура

Консенсус предшествует исполнению SQL batches в изменённом PostgreSQL/BCDB. Coordinator линкует vendored NuRaft, а не новый движок WAL replication. Raft log содержит команды; каждый узел исполняет их и генерирует собственный PG WAL. Общим consensus payload не является порядок физического WAL. [protectdb_modules/CMakeLists.txt](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/CMakeLists.txt#L9-L14) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395)

```text
client/gateway -> SQL batch NuRaft -> commit callback -> executor queue
 -> workers изменённого PG -> предполагаемые PG commit + ledger/result (ledger source отсутствует)
```

## Durable state и граница протокола

По умолчанию storage Raft — `durable`; есть явный in-memory mode. Durable state/config сериализуются отдельно и заменяются через write, fdatasync, rename, fsync каталога. Segmented log ведёт собственный durable progress. Корректность библиотеки зависит от выполнения контрактов storage callbacks. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375) [protectdb_modules/src/durable_state_mgr.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_state_mgr.cxx#L324-L365) [protectdb_modules/src/raft_storage_common.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/raft_storage_common.cxx#L96-L150)

Vendored vote handler использует каноническое сравнение last term/index и ограничение голоса. Выборы, AppendEntries и membership реализует NuRaft; полного аудита библиотеки/concurrency не проводилось. Протокол смены состава библиотеки нужно отличать от точного joint-consensus алгоритма §6, не выводить эквивалентность из имени зависимости. [NuRaft/src/handle_vote.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_vote.cxx#L334-L343)

## Commitment и завершение SQL

`pg_state_machine::commit` разбирает committed batch и ставит его в очередь. Возвращаемый ACK содержит request ID/log index и сам по себе не доказывает завершение SQL. `last_commit_index()` возвращает atomic cursor предполагаемого durable prefix для redelivery; отсутствие SQL ledger implementation не позволяет проверить его end-to-end устойчивость. Отдельный result-wait API отслеживает завершение. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587-L655) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L658-L715)

Доступные call sites режима `safe` проверяют digests entry/item и вызывают startup/prefix recovery; обязательная ledger implementation отсутствует, поэтому end-to-end durable applied recovery не установлено. Он выбирает blocking append result NuRaft вместо asynchronous placeholder. **Режим важен:** apply-ledger в CLI по умолчанию `off`, хотя durable Raft storage включён. Гарантии safe-mode не распространяются на любой запуск. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375) [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

Это не идентичное исполнение произвольного SQL на stock PG. Fork меняет worker execution и transaction paths; native commit содержит BCDB ledger/failpoint handling. Deterministic sequence allocation, ошибки, volatile functions, DDL, child transactions и прямой доступ к PG требуют отдельной проверки. Общего порядка команд недостаточно для детерминированности SQL. [safedb/src/backend/access/transam/xact.c](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/access/transam/xact.c#L2236-L2268)

## Recovery, membership, чтения и клиент

Startup открывает durable consensus state и вызывает safe-mode ledger validation до Raft callbacks. Доступные call sites выражают связь replay/progress; отсутствие ledger implementation не позволяет проверить SQL atomicity, terminal recovery и redelivery. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

Database snapshots явно вне scope: `apply_snapshot`/`create_snapshot` сохраняют только metadata, coordinator задаёт `snapshot_distance_=0`. Новый узел не получает PG database из этого snapshot API. Compaction нельзя включать без протокола установки состояния БД. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587-L655) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L1035-L1045) [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

Recovered membership сравнивается с CLI identities/endpoints; это не доказывает безопасную live-замену участников через CLI. Request IDs/result tokens и ledger call sites выражают retry-механику с недоступной SQL-реализацией, но перенос PG-driver session и exactly-once произвольного SQL не установлены. Fresh direct-PG reads требуют отдельного authority/publication контракта. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L658-L715)

## Проверки и применимость

Прицельный локальный source review; сборка, NuRaft cluster и modified-PG tests не выполнялись. Исходники durable storage/restart tests есть, но не считаются нашими результатами. Закреплённый modified PG не собирается в данном составе: обязательные по Makefile header/source ledger отсутствуют. Этот source blocker нужно разрешить до SQL-mode tests.

Для Q1–Q10 это command-log альтернатива physical WAL; Q15 показывает отсутствие database snapshot; Q16/Q17 — изменение задачи при переносе execution после agreement. Проверить crash между PG commit и сохранением applied prefix, повтор request, ошибку части batch, failover при ожидании result и недетерминированные SQL inputs. Native-WAL проект не может перенять эту схему без принятия ограничений fork execution model.

## Доступность и лицензия

- `ssudarshaniitb/protectdb`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
