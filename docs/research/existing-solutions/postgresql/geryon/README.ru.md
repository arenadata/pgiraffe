# GeryonProxy/geryon

[English](README.md) | Русский

**Углубление 2026-12-18:** тесты настоящего package на Go1.26.2 воспроизвели vote reset после reopen, unmatched-tail apply и расхождение memory/disk suffix. [Harness/output](architecture-analysis.ru.md). Startup/snapshot/error paths прослежены; distributed PG/SQL-loss experiment не выполнялся.

**Подробный разбор:** [архитектура, отказы и восстановление](architecture-analysis.ru.md).

**Основание:** разбор исходников, 2026-12-17; [`b789fa81a9f316b2398701a32925ed1ea27e0356`](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/GeryonProxy--geryon`. Исходники проекта не изменялись.

## Архитектура и реальный путь
Go PG/MySQL proxy встраивает собственный Raft для pool config, users, backend attach, cache invalidation. Coordinator создаёт/запускает node/FSM. Это **proxy-control WAL + backend PG WAL**, не репликация user writes БД. [Создание](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L177-L216), [FSM](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/fsm.go#L49-L132).

Success coordinator означает local append/start replication в `Node.Propose`, **не ожидание quorum/apply**. [Ответ](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L470-L484), [propose](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L898-L930). Leader commit проверяет term выбранного индекса. Но follower после WAL error только логирует и продолжает success/commit, ограничивает commit всем локальным хвостом; прочитанные role/term transitions не сохраняют hard state. Vote response отвергает больший term, но granted response не обязан соответствовать текущему election term. [Commit](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L637), [follower](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555), [vote response](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L475-L502), [roles](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L640-L663).

Условные риски: задержанный старый granted vote считается в новых выборах; disk error/restart теряет подтверждённый control entry; local-only успешная config proposal исчезает при failover. Это сценарии по коду, не эксперименты. Apply логирует FSM error, но двигает lastApplied: cursor не доказывает materialized config. [Apply](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L981-L998).

Snapshot/compaction — только proxy metadata, не PG backup/replay/rewind. Rows/WAL/MVCC/commit/session обрабатывает PG. SQL current-term commit, primary fencing, SQL ReadIndex, dedup из proxy consensus не следуют. Q4/Q8–Q10/Q13–Q17: полезное разделение **proposal acceptance, durable quorum, successful apply**. Deep source review и три изолированных real-package tests на внешнем Go1.26.2; без PG/distributed runtime. Startup/snapshot/success/error paths прослежены; полные membership/network fault behavior не проверены.

## Доступность и лицензия

- `GeryonProxy/geryon`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
