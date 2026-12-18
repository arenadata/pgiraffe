# xinrongpeng14-web/shardpg

**Глубокая перепроверка, 2026-12-18:** Source traces теперь охватывают границы RDL/physical ACK, prepared verdict ordering, maintenance FULL/FPI/CLOG/MVCC/END baseline и learner admission с receipt до hardstate и ACTIVE. Это выбранные установленные по source механизмы; end-to-end failure/concurrency и полный distributed SQL остаются частичными.

[Подробный архитектурный разбор](architecture-analysis.ru.md): цепочки, состояние, crash windows и ответы Q1–Q20.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-18; [`4f4e5453497d6eed1a7fa5944cda488f1e6429fa`](https://github.com/xinrongpeng14-web/shardpg/tree/4f4e5453497d6eed1a7fa5944cda488f1e6429fa). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/xinrongpeng14-web--shardpg`. Исходники проекта не изменялись.

## Вывод и границы

Эксперимент PG16/Citus с несколькими Raft-группами, форком и расширениями; это не Raft над всем WAL vanilla PG. Group 0 управляет control state, data groups связывают partition WAL с consensus descriptors. Проверенная ветка существенно новее основного тела README и исторического P6-аудита. В частности, код уже содержит durable membership machine: старое утверждение «joint consensus отсутствует» нельзя переносить на эту ревизию.

```text
патченный захват PG WAL -> partition physical stream (ParWAL)
                       <-> RDL descriptors / ingress evidence с identity
                           -> Raft commit группы -> physical/application effects
control group 0 -> routing/membership; transaction verdicts -> shard state
```

## Журналы, durability и Raft

RDL — отдельный event log, не переименование `pg_wal`. API различает Raft entries и доказательства physical ingress. Последние не продвигают index/commit: они связывают local incarnation, PLSN и bytes до согласования/сверки. Это конкретный механизм обработки crash-gap между хранилищами. [pg-raft-src/include/raft_durable_log.h](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114)

`write_event` пишет header/payload и вызывает fdatasync до публикации offset. `rdl_commit` сохраняет отдельное событие. Hardstate: временный файл, sync, rename, sync каталога. Неопределённый результат записи может отравить journal, а не трактоваться как отсутствие записи. [pg-raft-src/src/raft_durable_log.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L4162-L4225)

Vote freshness сравнивает last term, затем index. Выборы сохраняют term/self-vote перед запросом голосов и перепроверяют effective membership перед победой. Кандидат commit вычисляется по membership-aware progress и должен относиться к current term. Follower ограничивает commit последней записью, совпадение которой доказано этим запросом, а не локальной вершиной. Это проверенные пути Figure 2/§5.4, не доказательство всей интеграции. [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5034-L5046) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L18420-L18510) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L15976-L16031) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558)

## Стык с PostgreSQL

Проект добавляет WAL insert и buffer/recovery hooks, partition storage/replay. Использует PG workers, libpq RPC, SPI projections и transaction callbacks, но вводит собственное shard transaction/visibility state. Смена shard primary не равна нативному promotion всего инстанса.

`PartWALXactCallback` выполняет pre-commit/pre-prepare. Partition flush сначала реплицирует data, затем создаёт и реплицирует transaction marker. Порядок намеренно не позволяет публиковать committed marker для работы с неудачной попыткой quorum. Native local commit и distributed shard verdict — разные решения. [pg-partdist-src/src/pg_partdist.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/pg_partdist.c#L85-L215) [pg-partdist-src/src/wal/partwal_sync.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L2540-L2607)

SQL metadata — проекция: follower ACK должен опираться на durable RDL и matching physical ParWAL, не ждать SQL-table update. Apply-код сам описывает расхождение rollback RPC-транзакции и applied progress в shared memory. Перед трактовкой `last_applied` как durable SQL completion нужно проверить фактическую сверку и восстановление проекций. [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L20529-L20558) [pg-raft-src/src/raft_apply.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_apply.c#L328-L415)

## Membership, recovery и клиент

Текущий membership-модуль считает большинство старого и нового состава отдельно и различает effective appended и committed configuration. Проверенный administrative capability helper разрешает изменения control group 0; physical admission/retirement data groups — отдельный механизм. Наличие joint arithmetic ещё не доказывает полноценную live-реконфигурацию data groups. [pg-raft-src/src/raft_membership.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L291-L308) [pg-raft-src/src/raft_membership.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_membership.c#L545-L585) [pg-raft-src/src/raft_consensus.c](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L1820-L1838)

Repair связывает identity-bound RDL, unresolved ingress/conflict fences, snapshots и physical baselines. RDL snapshot сам по себе не доказывает соответствия relation files. Нативный `pg_rewind` не заменяет shard-level repair. Проверять installation, сохранение incarnation и replay до допуска чтений/голосования. [pg-raft-src/include/raft_durable_log.h](https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L114)

В рассмотренных путях не установлены прозрачная миграция клиентской транзакции и exactly-once SQL retry. Prepared verdict и baseline/admission ordering прослежены по source; concurrent recovery, DDL, child XIDs и чтения после переключения требуют integration tests. Исторические дефекты — сообщения автора; часть механизмов уже изменена.

## Выполненные проверки и остаток

Локально на закреплённом checkout выполнены:
- `python3 pg-raft-src/test/test_membership_machine.py`: 1 test passed; компиляция C-модуля и проверки append/commit/truncate, арифметики кворумов.
- `TEST_TMPDIR=<внешний run-каталог> python3 pg-raft-src/test/test_raft_durable_log.py`: 2 tests passed; изолированные recovery, locking, injected I/O failures и повторное использование восстановленного состояния event log.

Логи сохранены во внешнем run-каталоге: `shardpg-membership-test.log`, `shardpg-rdl-test.log`. Это повторный запуск module tests автора, не кластерные/power-loss испытания и не проверка всего consensus-файла на 40 833 строки. PG/Citus не собирались, контейнер не запускался; готовые binaries/data исключены из checkout.

Для PGiraffe трасса различает descriptor identity, physical bytes, transaction verdict и SQL projection progress. Normal/error/restart source ordering установлен в названных путях; далее нужны реальные interrupted baseline/admission, prepared-outcome delivery, idle failover и transport/fork/concurrency fault tests. Это частичный архитектурный разбор.

## Доступность и лицензия

- `xinrongpeng14-web/shardpg`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
