# PolarDB X-Paxos: seven brief answers

English | [Русский](analysis-brief.ru.md)

These answers apply the [common questions](../analysis-questions.md) to a Paxos-derived comparison case. The [detailed analysis](architecture-analysis.md#six-question-analysis) covers the first six.

## 1. Consensus and WAL

X-Paxos commits indexes in a WAL-position log. The DMA advance thread resolves an index to a WAL position. The normal synchronous primary waits in `XLogFlush` before it publishes commit status. Permanent page writes use a page-LSN barrier; streaming recovery uses the committed WAL position. Configuration application and PostgreSQL redo are separate. Suffix truncation does not establish repair of divergent relation files. [Details](architecture-analysis.md#1-consensus-and-wal).

## 2. Clients after primary change

X-Paxos detects a role change. PostgreSQL demotes the former primary and promotes a ready replacement. A libpq host list with `target_session_attrs=read-write` helps find a writable server on reconnection. Sessions and open transactions do not move. A lost COMMIT reply leaves the result unknown. [Details](architecture-analysis.md#2-client-failover).

## 3. Initial state and catch-up

A data follower starts from a physical base backup that includes DMA files. It replays from a local checkpoint and streams missing WAL on the selected history. A matching backup and retained WAL are required. No checked path proves an atomic snapshot of both stores or retention without a gap. [Details](architecture-analysis.md#3-initial-state-and-catch-up).

## 4. Live membership

Configuration entries change the voter set. A learner must catch up by log index before promotion. Its progress does not prove SQL readiness. A timed-out change may still apply. The verified calculation uses one voter set. Verify current membership before retrying a change. [Details](architecture-analysis.md#4-live-membership).

## 5. Replication modes

PostgreSQL physical streaming sends WAL between data nodes. X-Paxos sends position and configuration entries separately. The normal DMA wait is inside `XLogFlush`; native PostgreSQL SyncRep can add a later wait. SQL `synchronous_commit=off` can skip the DMA backend wait in the asynchronous path. The default-disabled X-Paxos library async mode is a separate setting. [Details](architecture-analysis.md#5-replication-and-wait-modes).

## 6. Exact log unit

A normal indexed entry contains a flushed WAL position and timeline, with an entry term and operation. It can cover multiple records or transactions. The DMA append thread produces it from local flush progress. Committing it publishes a WAL boundary; PostgreSQL redo applies the bytes from the other stream. Configuration entries also change membership. [Details](architecture-analysis.md#6-log-unit-producer-and-apply).

## 7. Setup and migration

Use `standalone` on empty paths for a local three-node demo. Verify the order and stock on a data follower. No stock PGDATA import is established. Rehearse a separate logical copy before switching clients. [Adoption](adoption.md).
