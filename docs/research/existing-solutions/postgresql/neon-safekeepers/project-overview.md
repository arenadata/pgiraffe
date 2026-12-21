# Neon Safekeepers: project overview

English | [Русский](project-overview.ru.md)

Neon separates PostgreSQL execution, durable WAL voting, and page storage. This lets a replacement compute start from a selected history without copying the failed compute's data directory. See [the data path](architecture-overview.md) and [initial state](architecture-analysis.md#3-initial-state-and-catch-up).

## 1. Components

| Component | Role |
| --- | --- |
| Patched PostgreSQL and preloaded `neon` extension | Execute SQL, generate WAL, and run the WAL proposer. The proposer feeds quorum progress into PostgreSQL's native synchronous wait. |
| Safekeepers | Store physical WAL bytes, durable acceptor metadata, and term history. They vote on WAL history and do not execute SQL. |
| Page server | Ingest committed WAL and provide versioned pages and compute base backups. |
| Compute tools and storage controller | Bootstrap compute and coordinate membership changes, respectively. |
| Hosted service and proxy | Detect and replace failed compute, then route new connections by endpoint ID. |

**Sources:** [Neon study: extension or core](../../neon.md#8-extension-or-core), [bootstrap](../../neon.md#5-recovery-and-bootstrap), [membership](../../neon.md#4-membership), and [hosted failover](user-experience.md#1-connection-and-failover).

## 2. Scope and evidence

**Classification:** Paxos-derived WAL consensus analogue. Neon's executable model describes a Raft-like protocol. See [the original protocol classification and model limits](../../neon.md#overview).

**Public implementation:** Neon revision [`fa504217c61bbcaf5c512d75830564541f917f8f`](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). The [earlier PG16 review](README.md#recheck-quorum-feedback-reaches-native-synchronous-commit) and the [PG17 fork review](../../neon.md#8-extension-or-core) use different server gitlinks at that revision. Neither establishes the build of a hosted instance.

**Service evidence:** [Neon high availability documentation](https://neon.com/docs/introduction/high-availability) describes hosted operations. The public source trace establishes specific mechanisms. It does not certify the hosted partitions, routing, or upgrade behavior. [No Neon runtime measurements](experiments.md#1-prior-results) are available in this dossier.
