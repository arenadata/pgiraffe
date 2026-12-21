# hanzoai/sql


[Подробный разбор архитектуры и executable paths](architecture-analysis.ru.md).

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`ad40d55ca2242662b5806707aa8ba19845da210c`](https://github.com/hanzoai/sql/tree/ad40d55ca2242662b5806707aa8ba19845da210c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/hanzoai--sql`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Реальный main создаёт Kine.Store через точный hanzo.ai/ha v1.1.3 CAS client без candidate provider. Takeover видит только self: default FinancialSyncStrict отвергает zero healthy peers; StandardAsync может продолжить без cluster-wide ranking. Go1.27.1 получен, selected tests остановились на загрузке luxfi/consensus v1.36.95 и luxfi/crypto v1.20.2; test cases не запускались. External server algorithm/durability недоступны.

## Переклассификация: native PG HA с внешним Quasar protocol
Это не просто неизменённый PG fork: `cmd/sqlha` содержит Go supervisor/fenced proxy с external `hanzo.ai/ha v1.1.3` (Quasar/Kine lease API). **Локальный Raft engine не установлен**; точный external client adapter проверен, configured authority server algorithm недоступен. [Dependency](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/go.mod#L1-L10), [imports](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L25-L31).

Supervisor API: read lease -> reject unknown/regressive -> select supplied candidates (main видит только self) -> CAS new epoch -> promote local standby -> advance/assert PG fence epoch -> publish write authorization. [Read/fail closed](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L663), [candidate](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1030-L1068), [CAS/promote](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1103-L1132). Demotion снимает write authority, включает default read-only/reload, завершает stale writers и возвращает combined errors; PG stop в этом методе нет. Proxy закрывает active connections без authorization. [Demotion](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L895-L920), [proxy fence](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397).

Топология: external authority metadata + local fence table + native SQL/WAL/physical replication. Периодическая проверка fence row не равна per-commit token/защите direct bypass. Data quorum остаётся sync-policy/candidate-admission задачей. WAL Raft index/apply gate, InstallSnapshot, joint membership, SQL ReadIndex, serial dedup здесь не установлены.

## Доступность и лицензия

- `hanzoai/sql`: публичные исходники; основание лицензии: [COPYRIGHT (PostgreSQL-style)](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/COPYRIGHT), [LICENSE (MIT)](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/LICENSE).
