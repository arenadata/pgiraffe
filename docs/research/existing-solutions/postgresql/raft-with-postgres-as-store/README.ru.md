# ArturMarekNowak/RaftWithPostgresAsStore

[English](README.md) | Русский

**Основание:** разбор исходников и углублённая проверка, 2026-12-18; [`15c76f2c51959d05bceaa641acccdbff7d26c2b2`](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/tree/15c76f2c51959d05bceaa641acccdbff7d26c2b2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ArturMarekNowak--RaftWithPostgresAsStore`. Исходники проекта не изменялись.

## Архитектура и журналы

HashiCorp Raft 1.7.3 получает один PostgresAccessor как FSM, LogStore, StableStore и SnapshotStore. GORM сохраняет локальные application/log tables. Это PostgreSQL-backed Raft, не консенсус physical WAL базы. Startup безусловно запрашивает singleton bootstrap; поведение join и existing state требует проверки.

[setup/raft.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/setup/raft.go#L13-L40) [internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L127-L168)

## Нарушения storage contract

StableStore.SetUint64 делает UPDATE/CREATE, игнорирует ошибки и возвращает nil. Figure 2 требует реального durable vote до ответа; adapter может подтвердить неудачную persistence. Get создаёт пустой byte slice и вызывает binary.LittleEndian.PutUint64, которому там нет восьми байтов. Set трактует произвольные StableStore bytes как uint64 вопреки generic byte-value interface. Это установленные пути кода; live-PG test не выполнялся.

[internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L176-L215)

## Apply, recovery и клиент

FSM Apply обновляет/вставляет application rows, игнорирует ошибки и не объединяет эффект с durable applied-progress. Snapshot/Create/Open/Restore и DeleteRange вызывают panic как незавершённые. Snapshot catch-up, compaction и restart не завершены независимо от нормального протокола библиотеки. Local commit durability зависит от PG-настроек, которые adapter не фиксирует. Native SQL/walsender/recovery/promote/pg_rewind и PG-driver sessions не управляются этим API. Upsert сам по себе не задаёт retry/outcome policy для потерянного ответа.

[internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L49-L113) [internal/database/postgres_accessor.go](https://github.com/ArturMarekNowak/RaftWithPostgresAsStore/blob/15c76f2c51959d05bceaa641acccdbff7d26c2b2/internal/database/postgres_accessor.go#L171-L174)

## Оценка

Только source review, без сборки/DB test. Полезны контрпримеры storage interface для Q4/Q8/Q9 и atomic apply для Q16; это не законченный WAL-Raft. Проверить failed stable writes, restart/Get, snapshot request и crash между effect/progress. Углублённая проверка закрепила HashiCorp1.7.3 и проследила реальные candidate-byte vote callers; полный аудит библиотеки/live PG test не выполнялись.

## Доступность и лицензия

- `ArturMarekNowak/RaftWithPostgresAsStore`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.


Подробный [архитектурный разбор](architecture-analysis.ru.md): реальные пути, состояние, отказы и границы доказательств.
