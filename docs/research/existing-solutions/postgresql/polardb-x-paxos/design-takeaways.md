# PolarDB X-Paxos: design takeaways

English | [Русский](design-takeaways.ru.md)

For pgiraffe, the main reusable mechanism is the [placement of the commit barrier](#1-reuse). The [transport and persistence choices](#2-reject-or-rework) are separate decisions. The [comparison baselines](#3-comparison-baselines) clarify those choices.

## 1. Reuse

- Keep WAL generation, local flush, agreement, local SQL publication and redo as distinct progress positions. Treat term and timeline as history information. A numeric LSN cannot identify a history by itself.
- Put the strict write barrier before local commit-status publication and client success. Preserve local WAL progress for transport while the backend waits. Separate the page-LSN requirement from transaction-commit visibility.
- Keep election, promotion readiness, client admission and old-primary fencing separate. Distinguish learner log catch-up from physical recovery readiness.
- Expose the local, quorum and replay positions for diagnosis. Keep integrated process supervision if it simplifies deployment.

**Sources:** [Barrier placement](architecture-analysis.md#1-consensus-and-wal), [election and recovery](../../polardb.md#4-election-and-leadership-change), [administrator diagnostics](admin-experience.md#2-diagnose).

## 2. Reject or rework

- The [current pgiraffe constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) requires Raft modules to implement inter-node replication. Do not copy native inter-node PostgreSQL streaming or require the native SyncRep wait. The original study's proposal to keep stock transport is a comparison idea; it conflicts with the current constraint. Local WAL generation, storage and redo remain candidates.
- A second position log saves duplication of WAL payloads in X-Paxos. It also introduces history binding, retention and restart reconciliation. Require a demonstrated benefit before selecting two stores over a data-bearing Raft log.
- Require durable term and vote updates before their replies. A metadata `flush` label, CRC and fail-stop error policy do not supply a storage barrier.
- Do not allow an unqualified async bypass in a strict durability mode. Do not count a logger as a ready data primary. Do not use WAL truncation as a proof of page repair. Do not transfer a fresh-read guarantee from an election timer or quorum LSN alone.

**Sources:** [Original transport proposal](../../polardb.md#deployment-and-transfer-to-pgiraffe), [metadata sync gap](architecture-analysis.md#new-finding-metadata-flush-is-not-durable-sync), [replication modes](architecture-analysis.md#5-replication-and-wait-modes), [rejoin limits](../../polardb.md#6-replay-and-rejoin).

## 3. Comparison baselines

| Case | What it shows |
| --- | --- |
| [BiHA](../../biha.md#3-three-different-thresholds), vendor-documented HA baseline | Native physical streaming and a configurable write threshold. Compare the write threshold, election eligibility and membership separately. The public documentation does not establish every internal durability path. |
| [Neon](../../neon.md#1-wal-and-durability), Paxos-derived analogue | Separate safekeepers hold WAL, and [quorum feedback](../../neon.md#2-sql-and-page-server-progress) feeds the SQL wait. Safekeeper commitment and pageserver or compute visibility are separate. |
| [Open PolarDB X-Paxos](../../polardb.md#deployment-and-transfer-to-pgiraffe), Paxos-derived analogue | Local data pages with separate WAL and position streams. Core flush checks put the normal synchronous wait before status publication. The metadata sync and recovery limits apply to the pinned source. |
| [Dirac](../dirac-pg-raft/analysis-brief.md#6-what-exactly-is-stored-and-replicated-in-the-raft-log), Raft implementation | Its inter-node ledger carries WAL bytes and operations. Its Raft apply materializes WAL before separate PostgreSQL redo. Compare its synchronization and local delivery modes separately. |

**Sources:** Linked studies. These comparisons do not rank product reliability.

## 4. Open design questions

Can one authoritative Raft history bind accepted WAL bytes to vote eligibility without a second ledger? Which core hooks cover every publication path, including prepared transactions? Can a buffer writer wait at a quorum barrier without preventing transport and demotion? What storage and purge rules preserve both bootstrap coverage and repair after an archive outage? What check lets a fresh read use a current snapshot during an authority change? The [experiment plan](experiments.md) isolates some of these questions.

**Sources:** [Original open questions](../../polardb.md#open-questions), [upstream experiment proposals](../../polardb.md#8-what-to-test-in-upstream-postgresql).
