# Neon Safekeepers: component architecture

English | [Русский](architecture-overview.ru.md)

**Basis:** static source review, 2026-12-22; `fa504217c61bbcaf5c512d75830564541f917f8f`. No builds, tests, PG or services ran. Earlier checks retain their original dates and scope. [README](README.md) · [Source verification](source-verification.md).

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

Boxes denote distinct responsibilities/services. Walproposer runs in PG; a safekeeper is not a PG standby. Downstream PG framing is not replication between two SQL PGs. The page-request arrow does not establish global SQL authority. Normal/recovery streams and primary/replica compute differ; see [modes/boundaries](commit-barrier-analysis.md). [Feedback][feedback], [send][send], [prepare][compute], [page service][ps-page].


## Distinct serving and bootstrap paths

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

Recovery serving can send accepted suffixes up to flush; this does not authorize ordinary pageserver materialization as committed history. Replica bootstrap skips primary synchronization, which could displace a live proposer. Static and Replica are not equivalent to a writable Primary. [Serving][send], [bootstrap branches][compute].

WAL transport and SQL waiting conditions are separate axes. `remote_write/on` receive synthetic quorum write/flush; `remote_apply` adds the pageserver disk frontier; `local/off` do not supply the same quorum wait. The diagram shows the successful configured path, not every session override/cancellation. [Mode matrix and conditions](commit-barrier-analysis.md).

[compute]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute.rs#L1600-L1657
[feedback]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2205
[ps-page]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2188-L2285
[send]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L755


Remote feedback in the diagram means the validated-visible frontier; legacy generation=None and disabled update processing have separate branches. Storage-generation validation is not SQL-authority validation. [Publication][remote-publish], [validation][remote-validate].

[remote-publish]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/remote_timeline_client.rs#L2374-L2436

[remote-validate]: https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/deletion_queue/validator.rs#L135-L185
