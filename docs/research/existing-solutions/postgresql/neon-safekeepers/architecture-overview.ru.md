# Neon Safekeepers: архитектура компонентов

[English](architecture-overview.md) | Русский

**Основание:** статический source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. Сборки, тесты, PG и сервисы не запускались. Результаты прежних проверок сохраняют исходные даты и область. [README](README.ru.md) · [Source verification](source-verification.ru.md).

```mermaid
flowchart TB
 C["PG client / endpoint proxy"] --> PG["PostgreSQL fork + neon: SQL / native transaction state"]
 PG --> WP["Walproposer: term/history and WAL"]
 WP <-->|"vote / elected / append / flush ACK"| SK["Safekeepers: raw WAL + control metadata"]
 SK -->|"ordinary stream capped by commit LSN"| PS["Pageserver ingest: versioned page FSM"]
 PS --> L["Local layers + disk_consistent_lsn"]
 PS -->|"disk-consistent feedback"| SK
 L --> R["Remote layers / index + projected remote LSN"]
 R --> V["Generation validation: visible remote LSN"]
 SC["Storage controller / persistent generation"] --> V
 V -->|"remote retention feedback"| SK
 PS -->|"page at LSN / validity interval"| PG
 WP -->|"quorum feedback to native SyncRep"| PG
 CT["Compute tools / control plane"] -->|"selected LSN + basebackup / fresh PGDATA"| PG
```

Boxes обозначают разные responsibilities/services. Walproposer работает в PG, safekeeper не PG standby. Downstream PG framing не означает replication между двумя SQL PG. Стрелка page request не равна global SQL authority. Normal/recovery stream и primary/replica compute различаются; [режимы и границы](commit-barrier-analysis.ru.md). [Feedback][feedback], [send][send], [prepare][compute], [page service][ps-page].


## Различающиеся пути передачи и bootstrap

```mermaid
flowchart LR
 SK["Safekeeper accepted WAL"] --> CW["Commit watcher"]
 CW --> PS["Ordinary pageserver materialization"]
 SK --> FW["Flush watcher + requested-term guard"]
 FW --> HR["Walproposer / peer recovery of accepted history"]
 P["Primary compute bootstrap"] --> SY["Sync safekeepers / choose LSN"]
 SY --> BB["Pageserver basebackup at selected LSN"]
 RP["Replica compute bootstrap"] --> L["Latest pageserver LSN: request 0"]
 L --> BB
 ST["Static compute bootstrap"] --> F["Fixed LSN"]
 F --> BB
 BB --> PG["Fresh local PGDATA"]
```

Recovery serving может передавать accepted suffix до flush, но этот путь не даёт pageserver права материализовать его как committed history. Replica bootstrap не запускает primary sync: он мог бы вытеснить живого proposer. Static и Replica не приравниваются к writable Primary. [Serving][send], [ветви bootstrap][compute].

Транспорт WAL и условие ожидания SQL — разные оси. `remote_write/on` получают synthetic quorum write/flush, `remote_apply` — дополнительный pageserver disk frontier, `local/off` не дают того же quorum wait. Схема показывает успешный configured path, не все session overrides/cancel. [Матрица и условия](commit-barrier-analysis.ru.md).

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755


Remote feedback на схеме означает validated-visible frontier; legacy generation=None и отключённая обработка updates имеют отдельные ветви. Проверка storage generation не равна проверке SQL authority. [Publication][remote-publish], [validation][remote-validate].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185
