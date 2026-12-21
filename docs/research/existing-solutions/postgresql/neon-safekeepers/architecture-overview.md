# Neon Safekeepers: architecture overview

English | [Русский](architecture-overview.ru.md)

One write compute runs SQL. External acceptors make WAL durable and establish history. The page server consumes the committed prefix and serves versioned pages.

```mermaid
flowchart LR
    app["SQL client"] --> proxy["Hosted endpoint proxy"]
    proxy --> pg["Patched PostgreSQL compute"]
    pg ==>|"Locally flushed WAL"| prop["WAL proposer worker"]
    prop ==>|"WAL ranges; term; commit LSN"| sk["Safekeeper voter set"]
    sk -->|"Complete-record flush LSNs"| prop
    prop -->|"Synthetic SyncRep feedback"| pg
    sk ==>|"Committed WAL"| ps["Page server"]
    ps ==>|"Versioned pages and base backup"| pg
    ctl["Storage controller"] -.->|"Membership generations"| sk
    ctl -.->|"Voter configuration"| prop
```

## 1. Data and feedback

Follow [WAL receipt, quorum commit, and page ingest](architecture-analysis.md#1-wal-head-commit-and-apply). The proposer obtains a quorum position on the active history. The page server's ingest and persistence positions are separate. See [other transport and read modes](architecture-analysis.md#5-transport-and-operating-modes).

## 2. Authority and replacement

The [membership controller](architecture-analysis.md#4-membership-change) changes voter configuration and the proposer runs the term election. [Compute bootstrap](architecture-analysis.md#3-initial-state-and-catch-up) chooses an LSN for base backup; the hosted proxy [routes new clients](user-experience.md#1-connection-and-failover). A proxy route update and a safekeeper term change are distinct events.

The diagram omits broker discovery, page-server sharding, remote storage, and read-only computes. Compare [local and hosted operations](admin-experience.md).

**Sources:** [Original Neon study](../../neon.md#overview), [WAL and durability](../../neon.md#1-wal-and-durability), [membership](../../neon.md#4-membership), and [hosted operations](user-experience.md#1-connection-and-failover).
