# PolarDB X-Paxos: architecture overview

English | [Русский](architecture-overview.ru.md)

The [two streams](#1-two-streams) meet at the follower flush check. The [progress positions](#2-progress-positions) keep consensus and PostgreSQL redo distinct. The [server barriers](#3-server-barriers) consume the agreed WAL position.

## 1. Two streams

```text
Primary PostgreSQL           physical WAL             Follower PostgreSQL
SQL -> WAL -> local flush -------------------------> walreceiver -> WAL flush
              |                                                           |
              v                                                           v
Primary DMA append thread   X-Paxos descriptors      Follower DMA append check
              |------------------------------------> check WAL -> flush descriptor
              |<------------------------------------ report accepted index
              v
       commit index -> advance thread -> committed LSN / timeline
```

WAL can arrive before commitment. A follower's normal descriptor acknowledgement requires both matching WAL flush progress and a flushed descriptor batch. It does not require the follower to replay the WAL.

**Sources:** [WAL and descriptor trace](../../polardb.md#2-from-follower-disk-to-committed-wal), [entry producer](../../polardb.md#1-from-wal-to-a-consensus-entry).

## 2. Progress positions

| Position | Meaning |
| --- | --- |
| WAL receive, write and flush | Local availability and durability of bytes. Keep timeline and physical term with the position. |
| Consensus log head | Last local X-Paxos entry index. It can advance before agreement. |
| Consensus commit index | Largest known committed prefix of the descriptor log. |
| Published consensus WAL position | LSN and timeline resolved from the committed index. A configuration or no-op entry can advance the index without extending WAL. |
| Configuration application | Installation of committed membership changes in X-Paxos. |
| PostgreSQL replay LSN | PostgreSQL recovery progress on the local data pages. It is not a consensus index or a generic `lastApplied` counter. |

**Sources:** [Entry and no-op forms](../../polardb.md#1-from-wal-to-a-consensus-entry), [commit publication](../../polardb.md#2-from-follower-disk-to-committed-wal), [membership apply](../../polardb.md#5-membership), [replay](../../polardb.md#6-replay-and-rejoin).

## 3. Server barriers

The primary's synchronous commit waits for the commit-record end LSN. A permanent page write instead waits for its page LSN. The streaming recovery path waits at the committed WAL position. Election, recovery readiness and authority for a fresh SQL snapshot are separate events.

**Sources:** [SQL and pages](../../polardb.md#3-sql-visibility-and-page-writes), [election and promotion](../../polardb.md#4-election-and-leadership-change), [barrier analysis](architecture-analysis.md#1-consensus-and-wal).
