# ShardPG / pg_partdist: Архитектурные выводы для PGiraffe

[English](design-takeaways.md) | Русский

**Основание:** статический source review, 2026-12-22; `4f4e5453497d6eed1a7fa5944cda488f1e6429fa`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

## 💡 Сертифицировать не только позицию, но и физические bytes

RDL ingress связывает identity, PLSN и незавершённое действие; descriptor commit нельзя принимать за доказательство наличия другого storage. Для PGiraffe полезен явный recovery contract между представлениями истории. Цена — копия ParWAL payload в RDL, hex (два символа на байт), serialization, дополнительные write/sync и reconciliation; фактическая стоимость не измерялась. [Contract][identity], [RDL writer][rdl], [payload encoding][entry-encode].

## 💡 Разделить данные baseline, пригодность и голос

OPEN → END_SEEN → checkpoint → COMPLETE → receipt → ACTIVE задают проверяемые этапы. ACTIVE не даёт vote и не разрешает donor cleanup. Это полезный образец bootstrap/admission; maintenance locks и transport assumptions существенны. [Baseline][baseline], [proof][proof], [admission][admission].

## 💡 Публиковать applied cursor после устойчивого SQL COMMIT

Текущий callback flush-ит `XactLastCommitEnd` и лишь затем продвигает shared cursor; ошибка fence-ит группу. Для PGiraffe полезно явно согласовать external progress с native transaction lifecycle. Нужны idempotent повтор и recovery после эффекта до сохранения cursor. [Callback][apply], [API][apply-api].

## ⚠️ Fail-closed COMMIT не откатывает физические изменения

Ошибка quorum может оставить relation truncate. Проект фиксирует divergence и требует baseline repair. Это подтверждает необходимость отдельно проектировать repair state и semantic visibility. [Failure][replicate].

## ⚠️ Цена собственного MVCC и нескольких групп

Shard-XID, TSO, Citus и core WAL/visibility patches дают иные semantics и большую поверхность сопровождения. Это не готовый выбор для PGiraffe с целью «кластер как один PG». Полезные механизмы нужно отделять от всей платформы. [Visibility][mvcc], [restriction][access], [patches][patches].

## ❓ Открытые обязательства

Полная concurrency композиция, все DDL/forks, data-group membership end-to-end, mixed-version upgrade и все client/read outcomes не доказаны. Не переносить успешные старые module tests на эти свойства. [Реестр](source-verification.ru.md).


## 💡 Разделять term certification и свежую authority

Committed epoch/no-op подтверждает current term; новый read barrier собирает собственные replies и повторно проверяет term/config/floor. Для отсутствующего DTX outcome дополнительно требуется settlement ранее captured prefix. Это разные доказательные обязанности, а не один флаг «лидер готов». Цена — quorum exchanges и сериализация. [Epoch][data-term], [read probe][read-probe], [decision prefix][decision-settle].

**Граница предыдущего вывода:** post-COMMIT callback подтверждает applied cursor после WAL flush, но ProcArray exit уже состоялся. Такой приём не следует описывать как атомарную первую публикацию всех SQL effects. [Native order][pg-callback-order].

[access]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L339-L366
[admission]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L28345-L28545
[apply]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L12395-L12545
[apply-api]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L21340-L21365
[baseline]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L844-L920
[identity]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/include/raft_durable_log.h#L1-L100
[mvcc]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/shard_visibility.c#L524-L595
[patches]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/patches/README.md#L34-L88
[proof]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L3705-L3920
[rdl]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_durable_log.c#L1730-L1798
[replicate]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/partwal_sync.c#L1800-L1868

[entry-encode]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L5828-L5855

[data-term]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26332-L26414

[read-probe]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L26452-L26526

[decision-settle]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-raft-src/src/raft_consensus.c#L32256-L32298

[pg-callback-order]: https://github.com/postgres/postgres/blob/e9067809ee722ed18152baed2191eaf92d770b29/src/backend/access/transam/xact.c#L2288-L2323

**Уточнение:** durability repair-сигнала и покрытие окна до его установки — разные обязанности. У marker есть file-sync/rename protocol, но сам marker создаётся после замеченной ошибки, а baseline временно блокирует relation. Эти условия нужны при сравнении цены repair для PGiraffe. [Marker][divergence-sync], [baseline][baseline-lock-scope].

[divergence-sync]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L4723-L4812

[baseline-lock-scope]: https://github.com/xinrongpeng14-web/shardpg/blob/4f4e5453497d6eed1a7fa5944cda488f1e6429fa/pg-partdist-src/src/wal/shard_fileset.c#L884-L930
