# Masahiko Sawada's pg_raft: brief answers

English | [Русский](analysis-brief.ru.md)

[Dossier](README.md) · [Analysis questions](../analysis-questions.md) · [Six mechanisms](architecture-analysis.md#six-analysis-questions)

**Evidence:** source review of the [pinned default build](project-overview.md#1-build-scope). No cluster result validates these answers.

## 1. Raft and PostgreSQL WAL

The prototype has an intended text-log head and a separate committed flag. Startup queries uncommitted rows for the intended log head. With only committed rows, it sets invalid tail fields and can then fail before sending RequestVote. The default build lacks a working commit/apply path. There is no barrier for native WAL delivery, flush, replay, SQL COMMIT or rejected-history repair. [Details](architecture-analysis.md#1-raft-log-and-postgresql-wal).

## 2. Client operation after a primary change

An election changes a worker role. It does not promote or fence a PostgreSQL server, route clients or migrate sessions and transactions. External failover would require reconnection and session setup. A lost COMMIT reply leaves the result unknown; the prototype supplies no outcome check or deduplication. [Details](architecture-analysis.md#2-client-operation-after-a-primary-change).

## 3. Initial state and catch-up

The operator provisions each database and creates local extension records. Startup loads those records. The project supplies no initial database image, snapshot position, or gap-free catch-up. [Details](architecture-analysis.md#3-initial-state-and-catch-up).

## 4. Live membership

The worker counts itself and the peers in its local group records. Local group changes and the remote-node test helper do not agree a new voter set. There is no safe live transition or defined removal path. [Details](architecture-analysis.md#4-live-membership).

## 5. Replication implementation

Custom RPCs use libpq and SQL to deliver election traffic. The default build sends empty heartbeats and has no complete text replication path. No built-in PostgreSQL physical or logical replication or synchronous COMMIT wait participates in this path. [Details](architecture-analysis.md#5-replication-modes-and-transport).

## 6. Exact log unit

The intended unit is an opaque text message from `propose_message(text)`, stored as `(term, index, data, committed)`. An AppendEntries request can carry multiple text values, but the follower does not append or apply them. There is no mapping to SQL, logical changes, pages or WAL, and no separate working agreement on voter configuration. [Details](architecture-analysis.md#6-log-unit-producer-and-apply).

## 7. Setup, adoption and verification

The warehouse order stays on the server that commits it. Worker elections cannot create a replica or migrate populated PostgreSQL. Keep clients on the original writer. [Setup and negative control](adoption.md).
