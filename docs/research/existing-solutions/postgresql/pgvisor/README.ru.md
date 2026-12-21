# dreamoutbox/pgvisor

[English](README.md) | Русский

**Углубление 2026-12-18:** minority isolation лидера сама не вызывает fence в прочитанном пути; stop/fallback errors не подтверждают остановку, resync может очистить PGDATA после игнорирования failed stop. Proxy способен повторить write после потери ответа без durable dedup. Независимая source-проверка, не runtime reproduction. [Подробности](architecture-analysis.ru.md).

**Подробный разбор:** [архитектура, отказы и восстановление](architecture-analysis.ru.md).

**Основание:** разбор исходников, 2026-12-17; [`7e335d2629ff40e967c26350bab9c906e88c2ac5`](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dreamoutbox--pgvisor`. Исходники проекта не изменялись.

## Вывод: библиотечные компоненты не являются активным путём выборов
Rust workspace содержит типы OpenRaft, log/FSM adapters и `FailoverOrchestrator`. Но поиск call sites по репозиторию **не нашёл `Raft::new` и consensus `client_write` в исполняемых приложениях**. `FailoverOrchestrator` используется своими тестами/exports, не sidecar monitor. Активные выборы опрашивают HTTP status, собирают reachable IDs, ждут пять пропусков и разрешают promote минимальному ID. [Реальный путь](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L165-L245). Это не voting/replication Figure 2. Зависимость или storage trait ещё не доказывают работу consensus cluster.

## Компоненты и отдельные журналы
`ClusterCommand` переносит registration, role, metadata, не SQL/WAL. Storage реализует durable vote/log callbacks и applied metadata; его WAL/state files отделены от PG WAL. Snapshot содержит nodes/roles/KV/membership управляющей FSM, не PGDATA. [Payload](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/types.rs#L19-L44), [adapter](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L165-L205), [apply](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L279-L308). Persistence FSM делает temp+fsync+rename, но в этом методе не sync каталога. [Persistence](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/state_machine.rs#L92-L112).

SQL -> sidecar-managed PG -> штатный WAL streaming/replay. Активные выборы ранжируют node ID, не сертификат наличия подтверждённой истории, и непосредственно вызывают promote. Путь неиспользуемого orchestrator не восполняет отсутствие production vote/log. [Семантика orchestrator](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/orchestrator.rs#L77-L120).

## Отказы, клиент, границы
Fencing делает immediate `pg_ctl stop`, при ошибке пытается убить child, не обеспечивая проверку результата. [Action](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L311-L355). Promote не доказывает наличие у минимального reachable ID всех подтверждённых транзакций. Условный сценарий: асимметричная HTTP-доступность даёт разные reachable sets и разные минимальные IDs; durable one-vote-per-term в активном monitor не найден. Это вывод по коду, не воспроизведённый split brain. Backup/PITR restore PG отделён от InstallSnapshot metadata FSM. SQL ReadIndex и client serial-number deduplication не установлены; deep proxy trace выявил риск повтора write с неизвестным outcome.

**Проверка:** manifests, core storage/FSM/orchestrator, call sites executables. Изолированная Rust toolchain/build не подготовлена; авторские тесты и PG не запускались. Q4/Q8–Q10/Q13–Q17: полезный пример проверки реальной проводки и PG supervisor actions. Рабочая Raft+PG интеграция на этой ревизии не установлена. Далее: подключить runtime/network Raft, определить data eligibility и membership/restore до проверки consensus claims.

## Доступность и лицензия

- `dreamoutbox/pgvisor`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
