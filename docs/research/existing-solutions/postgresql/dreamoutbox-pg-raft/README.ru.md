# dreamoutbox/postgresql-raft-extension

[English](README.md) | Русский

**Уточнение 2026-12-18:** искусственный empty AppendEntries harness доказывает receiver behavior; достижимость от native sender и потеря acknowledged SQL не установлены. Storage/error/rejoin/config paths разобраны отдельно. [Sender/publication boundary](architecture-analysis.ru.md).

**Подробный разбор:** [архитектура, отказы и восстановление](architecture-analysis.ru.md).

**Основание:** разбор исходников, 2026-12-17; [`0e0731eabe2f772bdf086367491f5bf04bccf6d2`](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dreamoutbox--postgresql-raft-extension`. Исходники проекта не изменялись.

## Вывод
PG18 PGXS/background-worker расширение: собственный C Raft фиксирует `SET_PRIMARY(node,term)`, затем согласует роли PG. SQL/WAL используют штатную физическую репликацию, опционально quorum synchronous. **Две истории:** file-backed control entries в `meta.dat/log.dat` (durability ограничена error paths ниже) и физический WAL/timelines PostgreSQL. Разбор исходников и standalone core tests, не аудит PG-кластера.

## Реальный путь и протокол
PGXS собирает core, glue, storage, transport, worker, fencing и PG actions. Self-vote persistence callback вызывается до RPC, но его результат игнорируется; freshness сравнивается лексикографически; commit проверяет term именно выбранного индекса по §5.4.2. Apply управляющей команды запоминает primary; promote разрешён только после commit `PRIMARY(self,term)`. [Выборы](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L298-L335), [votes](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L610-L633), [commit](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L390-L417), [apply](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L274-L300), [promotion guard](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L710).

Eligibility дополнительно сравнивает WAL timeline/position; quorum mode учитывает received-and-flushed WAL при отставшем replay. Но больший номер timeline всегда побеждает, а primary предпочтительнее standby на одном timeline независимо от LSN. Это не общее доказательство ancestry. [Локальная позиция](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L302-L340), [eligibility](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/wal_position.c#L1-L24).

## Устойчивость и воспроизведённые ошибки границ
Storage синхронизирует temporary file и делает rename, но игнорирует ошибку directory fsync. Важнее: core **отбрасывает boolean результата persistence**; ошибка загрузки состояния заменяется warning и term 0/пустым log. [Storage](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/storage.c#L94-L158), [callbacks](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L166-L178), [restore](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L464-L478). Figure 2 требует durable state до ответа: I/O error и restart могут стереть уже выданный голос/подтверждённую запись.

Follower AppendEntries ограничивает commit и возвращает `match_index` по **всему локальному хвосту**, а не префиксу, совпадение которого доказал запрос. Пустой запрос с prev index 1 может подтвердить/применить конфликтующую локальную запись 2 до её замены. [Путь](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L732-L782). Это проблема самого control log, независимо от PG.

**Выполнено:** upstream standalone `raft_core_test` прошёл. Отдельный [минимальный тест](boundary-test.c) воспроизвёл (1) выдачу голоса после `persist_meta=false`; (2) пустой AppendEntries с совпадением только index 1, подтверждающий/применяющий локальный index 2. Сборка `cc -Wall -Wextra -Werror -Isrc … src/raft_core.c`; сервисы, Docker и PG не запускались. [Вывод](boundary-test.log). Проверено конкретное поведение core, не end-to-end потеря подтверждённого SQL. Upstream simulation эти случаи не покрывает.

## Интеграция PG, восстановление, клиент
Quorum mode настраивает штатные `synchronous_commit=on` и sync names перед promote; ошибка настройки только логируется и promote продолжается. Нужна политика session override/cancellation. SQL execution и MVCC publication остаются нативными, не проходят через Raft apply. [Configure/promote](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c#L170-L246).

Lease проверяет свежие AppendEntries ACK. При потере полномочий по умолчанию fast shutdown postmaster; опциональный read-only fencing дополнительно завершает клиентские backend. Это существенно сильнее простой смены default GUC. Нужны проверки пауз и ошибок action; комментарий о тайминге не является доказательством при произвольных задержках. [Lease](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L653-L675), [fencing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/fence.c#L17-L113). Container rejoin script запускает offline rewind с retry и fallback basebackup. Joint consensus и InstallSnapshot в fixed-peer core не установлены. Соединения/транзакции не переживают shutdown, дедупликация retry не реализована.

## Для PGiraffe / дальнейшие проверки
Q4/Q8/Q9/Q13–Q17: полезны control-before-promotion и измерение flush-aware freshness. Q1–Q3/Q19 остаются вопросами видимости/чтения PG. Ошибки persistence, ACK конфликтующего хвоста и ancestry timelines необходимо разрешить до использования реализации как образца safety. Далее: failing-storage restart, promotion расходящихся историй и cancellation sync wait в изолированном PG18. Полная isolated PG18/PGXS build не подготовлена; container integration tests расширения не запускались.

## Доступность и лицензия

- `dreamoutbox/postgresql-raft-extension`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
