# PolarDB X-Paxos: project overview

English | [Русский](project-overview.ru.md)

The public PolarDB for PostgreSQL fork combines local PostgreSQL data files with a separate X-Paxos position log. Read the [component map](#1-components) and [evidence limits](#2-scope-and-evidence) before comparing it with Raft implementations.

## 1. Components

| Component | Responsibility |
| --- | --- |
| Patched PostgreSQL data node | Executes SQL, generates or receives physical WAL, and stores local data pages. Core changes couple commit and recovery to the consensus position. |
| Postmaster-managed DMA child | Runs the vendored C++ X-Paxos engine and the threads that append positions and publish agreement. |
| Logger | Receives and stores WAL without applying it. It cannot replace a data primary without additional state. |
| Cluster tool and `polar_monitor` | Provision nodes and expose diagnostic state. Neither is the consensus service. |
| Client or pool | Connects to a writable SQL server and reconnects when its server connection fails. |

See the [data flow](architecture-overview.md), [administrator steps](admin-experience.md) and [client behavior](user-experience.md).

**Sources:** [Original deployment study](../../polardb.md#deployment-and-transfer-to-pgiraffe), [client and bootstrap trace](../../polardb.md#9-four-architecture-questions), [monitoring extension build](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/contrib/polar_monitor/Makefile#L3-L8).

## 2. Scope and evidence

- **Classification:** P1 [Paxos-derived analogue](../study-priorities.md#p1-base-architectures--read-first), separate from the closed Enterprise [Parallel-RAFT implementation](../closed-implementation-boundaries.md). The open code is a server fork, not a stock PostgreSQL extension.
- **Vendor documentation:** the [X-Paxos description](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/doc/polardb/ha_paxos.md#L1-L11) claims zero data loss, and describes majority WAL persistence, page writes and replay. It does not qualify every configuration covered by the source.
- **Verified source:** the [normal WAL and descriptor path](architecture-analysis.md#physical-byte-ack-and-pg-barrier) and the [metadata sync gap](architecture-analysis.md#new-finding-metadata-flush-is-not-durable-sync) are both pinned to `92b47e57851bb29b58d3b5afb6c44751588122be`. Protected synchronous transactions and asynchronous SQL have different paths.
- **Runtime evidence:** the [prior review](architecture-analysis.md#validation-and-incomplete-coverage) records no executed cluster or power-loss test. Neither measured failover time nor operational maturity follows from the vendor description. See [proposed experiments](experiments.md).

**Sources:** [Original study](../../polardb.md), [prior deep recheck](README.md#recheck-concrete-coupling-of-position-entries-to-wal-bytes).
