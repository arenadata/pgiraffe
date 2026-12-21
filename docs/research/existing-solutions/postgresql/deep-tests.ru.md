# Выполненные проверки и пределы выводов

[English](deep-tests.md) | Русский

2026-12-18. Здесь выполненные эксперименты отделены от сценариев, выведенных по коду. Ревизии — в [source-manifest.json](source-manifest.json); точные версии библиотек/контракты — в соответствующем досье. PASS означает выполнение указанного assertion, в том числе assertion, демонстрирующего дефект. Это не сертификат системы.

| Объект | Выполненная проверка / наблюдение | Область и сохранённые доказательства |
|---|---|---|
| Native PostgreSQL17.6 | Primary в SyncRep wait скрывает insert от fresh primary snapshot; replayed standby уже видит строку. Cancel открывает local commit. Отдельный kill/restart открывает следующий local commit без требуемого remote ACK set | Настоящие изолированные primary/physical standby, official image по digest. Не Raft/election/power loss. [Процедура, JSON, logs](experiments/native-syncrep-boundaries.ru.md) |
| Geryon | Три добавленных теста вызывают реальный pinned package: reopen теряет vote; receiver принимает unchecked local tail; замена memory suffix оставляет прежние persistent entries | Go1.26.2, внешний overlay; без listeners/PG. [Harness](geryon/geryon_boundary_test.go), [output](geryon/geryon-boundary.log) |
| PySyncObj0.3.8 | Первый vote выдан; второй кандидат в том же процессе отвергнут; journal reopen сбрасывает term; второй кандидат получает vote того же term | Точная разрешённая нижняя версия зависимости, capturing transport без sockets. Координатор независимо перезапустил. Не все installed Patroni versions. [Harness](patroni-raft/experiments/pysyncobj_restart_vote.py), [results](patroni-raft/experiments/results.txt), [ограничения](patroni-raft/architecture-analysis.ru.md) |
| etcd/raft3.6.0 | Получить Ready, не вызвать Advance: дальнейшие ticks не выдают тот же Ready повторно. Advance разрешает следующий Ready (positive control) | Реальная pinned library, без C/PG. Доказывает остановку доставки, не автоматический retry и не failed-write positive ACK. [Harness/output](pgelephant-pgraft/architecture-analysis.ru.md) |
| Python wrapper | Три сценария реальных методов: truthy rejection засчитывается как подтверждение репликации; follower apply без DAO; DAO exception после cursor advance | AST-selected methods с transport/DAO doubles, без network/SQL DB. [Harness/output](raft-postgres-wrapper/architecture-analysis.ru.md) |
| ClusterGuard control | Пять выбранных author tests: три tail repair, rejected FSM snapshot, настоящая membership3→5 controllers | Для membership реальные локальные Raft nodes/temp stores; без PG. PASS2.007s. [Output](clusterguard-ha/clusterguard-recovery-membership.log) |
| ClusterGuard PG orchestration | Пять author tests: fence/verify/promotion ordering, rollback, rewind failure→reclone, both repairs fail, source-loss binding | Mocks/doubles, PG utilities не запускались. PASS0.004s. [Output](clusterguard-ha/clusterguard-pg-orchestration.log) |
| Patroni quorum resolver | Pinned tests/test_quorum.py:19 tests PASS | Python3.12 unit policy tests; без PG/DCS deployment. [Results](patroni-raft/experiments/results.txt) |
| Multigres | Выбранные policy/transition tests PASS, go/common/consensus0.008s | Go1.26.2 author unit tests, без distributed PG. [Results](patroni-raft/experiments/results.txt), [policy trace](multigres/architecture-analysis.ru.md) |
| ShardPG | RDL storage module suite:2 tests PASS, повторный запуск в deep pass | Изолированный C module, не patched PG/wire transport/full baseline install. [Текущий log](shardpg/shardpg-rdl-deep.log) |
| Quan Go line | Настоящие Wal.Append/reopen возвращают frame, PASS0.014s | Go1.25.3 module test, не Rust sender/PostgreSQL. [Log](quan-postgres-db/quan-go-reopen.log) |
| DB Branch | Два raftstore и три replication tests PASS | Go1.27.3 реальные packages; replication с mocked data service. [Commands/logs](db-branch/experiments/commands.txt), [storage](db-branch/experiments/db-branch-test.txt), [replication](db-branch/experiments/db-branch-replicate-test.txt) |
| Gorgona | Настоящий demote_node с mocked failed subprocess переводит состояние в STANDBY/fenced=True | Реальные systemctl/services не затронуты. [Harness](gorgona/experiments/gfm_stop_failure.py), [result](gorgona/experiments/extra-results.txt) |
| pgControlPlane | Prototype test PASS; production internal reconciler во внешней копии не компилируется (unused query/invalid type assertions) | Исходный checkout сохранён. Prototype PASS не проверяет production target. [Results](gorgona/experiments/extra-results.txt), [build-target trace](pg-control-plane/architecture-analysis.ru.md) |
| Hanzo SQLHA | Выбранные тесты **не запущены**: setup failed при получении недоступных luxfi modules, хотя Go1.27.1 подготовлен | Выполнено ноль test cases. Внешние library/server source остаются границей. [Failure record](gorgona/experiments/extra-results.txt), [actual-runtime trace](hanzo-sqlha/architecture-analysis.ru.md) |

## Сохранённые проверки предыдущего прохода

- ShardPG: один standalone membership-machine test и прежние два RDL tests, [membership log](shardpg/shardpg-membership-test.log), [RDL log](shardpg/shardpg-rdl-test.log). Повтор RDL не является дополнительным независимым suite.
- dreamoutbox: upstream C simulation и отдельный двухслучайный receiver/persistence harness, [simulation](dreamoutbox-pg-raft/dream-core-test.log), [harness](dreamoutbox-pg-raft/boundary-test.c), [output](dreamoutbox-pg-raft/boundary-test.log). Искусственный shorter empty RPC не доказывает reachable native-sender SQL-loss schedule; [оговорка](dreamoutbox-pg-raft/architecture-analysis.ru.md).
- ClusterGuard: прежний трёхузловой authorization-read/FSM-delay/deadline/quorum-loss test, PASS1.855s, [output](clusterguard-ha/clusterguard-auth-test.log). Проверял только control authorization.

## Source findings без выполненного системного контрпримера

Missing metadata fsync PolarDB, missing ledger files ProtectDB, worker/backend disconnect Orochi, conflict/apply PgFacade, lost-reply replay PgVisor, compacted FSM VALKV и условное разделение quorum pg-agent независимо проверены по source в указанной области — [перепроверки](independent-review.ru.md). Full product power-loss/SQL-loss experiment для них не заявляется. В 39 досье сохранены пределы, статические гипотезы не переименованы в runtime results.

Docker containers/network/volumes эксперимента были отдельными и удалены. Три неудачные попытки настройки сохранены вместе с успешным native run; это не неудачные safety tests. Исходные source trees/pins и пользовательские services сохранены. Toolchains/dependencies готовились во внешних caches/копиях; отсутствие команды в PATH не считалось достаточным блокером. Полная Rust/Java/patched-PG сборка и production benchmark в этом проходе не выполнены.

## Перепроверка воспроизводимости 2026-12-18

Portable PySyncObj harness теперь требует явный source path и сверяет package hashes. Исправлен неработающий относительный путь после копирования; повтор на exact0.3.8 подтвердил результат, wrong-source control отвергнут до import. [Инструкция/результат](patroni-raft/experiments/README.ru.md). Другие runtime-тесты в этом quality pass повторно не запускались.
