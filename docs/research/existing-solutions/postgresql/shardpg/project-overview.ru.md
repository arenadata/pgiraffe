# ShardPG / pg_partdist: Обзор проекта

[English](project-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

**ShardPG — патченный PG16/Citus с C-расширениями `pg_raft` и `pg_partdist`, где control group и группы данных согласуют разные состояния.** Data group связывает записи partition WAL с устойчивым RDL; последующий replay и shard-MVCC имеют собственные границы. Это не готовая замена репликации всего экземпляра PostgreSQL.

## Назначение, состав и область

`pg_partdist` захватывает WAL шардовых relations, хранит ParWAL, ведёт fileset/shard-XID/visibility и replay. `pg_raft` содержит consensus workers, SQL/libpq RPC, hardstate, RDL, membership и identity. Citus отвечает за распределённое выполнение; group 0 — за control metadata, data groups — за отдельные partition histories. В одном PG могут быть лидеры и последователи разных групп: promotion шарда не равен `pg_ctl promote` экземпляра. [Состав библиотек][build], [Raft][raft-build], [hook wiring][hook].

## Интеграция и зависимости

**Классы 3 + 4**, вместе со штатными workers/hooks и внешними SQL-соединениями. Патчи добавляют точки подключения, но также меняют xid stamping, visibility и WAL transaction payload. Это больше, чем extension на stock PG. База PG — `postgres/postgres@e9067809ee722ed18152baed2191eaf92d770b29` (16.14); gitlink Citus — `ad266a2c0a3c9bdab1426ed33d1bc2d9a7d74f45`. В исходном checkout gitlinks пусты и `.gitmodules` отсутствует; baseline и поставляемые patches следует учитывать вместе. [Патчи и порядок][patches], [visibility][visibility-patch].

## Что считать результатом согласования

RDL event, физические bytes, applied SQL projection и видимость строки — разные состояния. Одного `commit_index` недостаточно для объявления локальных relations пригодными к чтению. Bootstrap/admission дополнительно проверяют физическую baseline и incarnation. [RDL contract][identity], [admission][admission].

Точная модель и пределы: [барьеры](commit-barrier-analysis.ru.md), [проверка исходников](source-verification.ru.md).


RDL хранит не только позиции: `RAFT_OP_PARWAL` сериализует descriptor и hex-копию физических bytes. Отдельные control entries/ingress events имеют иной смысл. [Envelope][entry-encode], [append][entry-store].

## Процессы и workers

Внутри PG `pg_raft` регистрирует topology monitor, отдельный election worker при Raft mode, maintenance worker и apply worker. Блокирующее обслуживание и локальный SQL apply разделены. `pg_partdist` добавляет demux, TSO heartbeat и replay launcher с dynamic replay workers; это не отдельный sidecar на каждую группу. Разделение workers снижает зависимость heartbeat от блокирующего maintenance, но не доказывает отсутствие всех starvation/deadlock сценариев. [Raft registration][workers], [demux][demux], [TSO][tso-worker], [launcher][launcher], [dynamic replay][replay-worker].

[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/Makefile#L1-L76
[hook]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1220-L1255
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[raft-build]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/Makefile#L1-L70
[visibility-patch]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/0006-shard-visibility-hooks.patch#L1-L94

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855
[entry-store]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L6610-L6635

[workers]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/pg_raft.c#L1045-L1095
[demux]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/worker/demux_worker.c#L123-L144
[tso-worker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/tso_client.c#L826-L841
[launcher]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L1725-L1744
[replay-worker]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/replay/replay_worker.c#L1945-L1966
