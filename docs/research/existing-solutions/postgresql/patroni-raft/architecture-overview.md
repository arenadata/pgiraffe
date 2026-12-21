# Patroni: architecture overview

English | [Русский](architecture-overview.ru.md)

The [control path](#1-control-path) coordinates the PostgreSQL primary. The [WAL path](#2-wal-path) transfers database changes. The [client path](#3-client-path) sends SQL and receives PostgreSQL replies. Each path has its own failure boundary.

```mermaid
flowchart LR
    C[SQL client] --> R[Optional connection router]
    R --> P[Primary PostgreSQL]
    R -. "/primary health check" .-> H[Patroni HA loop and API]
    H -. "promote, stop, configure" .-> P
    H -. "lock and sync policy" .-> D[PySyncObj control voters]
    P ==>|Physical WAL| S[Standby PostgreSQL]
    S -->|Write, flush, replay feedback| P
```

## 1. Control path

**Verified source.** The Raft leader orders DCS commands. A conditional TTL key gives a Patroni node authority to manage the primary. PostgreSQL promotion is a separate action. A control-only witness can vote without holding WAL. See [authority and fencing](../../patroni.md#2-authority-and-fencing) and [membership](architecture-analysis.md#4-live-membership).

**Sources:** [Patroni leader and sync API](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L479-L521), [controller](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/raft_controller.py#L11-L27), [original study](../../patroni.md#4-promotion-recovery-and-failure-test).

## 2. WAL path

**Verified source and documentation.** PostgreSQL executes SQL on the primary, generates WAL, sends it through native physical replication and replays it on standbys. Patroni reads replication feedback and changes the native wait policy. `/sync` records eligibility policy. It can contain node identities and a quorum count; it is not a ledger of data acknowledgements. See [modes](architecture-analysis.md#5-replication-modes-and-acknowledgements).

**Sources:** [replication defaults](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/replication_modes.rst#L7-L13), [native feedback and durability](../../postgresql-synchronous-replication.md#2-which-copy-is-durable), [ordered policy transitions](../../patroni.md#3-three-decisions-about-one-commit).

## 3. Client path

**Project documentation.** An optional connection router can use `/primary` or `/read-write` to select an endpoint. This check is outside the SQL protocol. It does not enforce authority for each query already connected to PostgreSQL. See [client failure and retry](user-experience.md#3-transactions-and-retry).

**Sources:** [routing endpoints](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/rest_api.rst#L23-L35), [original client analysis](../../patroni.md#5-four-architecture-questions).
