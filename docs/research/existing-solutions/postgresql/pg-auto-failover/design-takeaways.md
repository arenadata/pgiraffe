# pg_auto_failover: PGiraffe design takeaways

English | [Русский](design-takeaways.ru.md)

Reuse [role convergence, admission and recovery checks](#1-reuse). Reject [native inter-node streaming as PGiraffe's replication design](#2-reject-and-check). Treat the monitor's separation from the data path as a [comparison tool](#3-comparisons-and-open-questions).

## 1. Reuse

- Keep desired role, locally completed actions and externally observable service readiness separate. Expose all three to operators.
- Separate WAL receipt, durable storage, chosen history, replay progress, write admission and member eligibility. The keeper's [single LSN report](architecture-analysis.md#1-wal-and-progress-boundaries) illustrates why the coordinate and sampling time must be explicit.
- Recheck actual replay immediately before promotion if a restart can invalidate an earlier observation. Repair a rejected history with an ancestry-aware mechanism; use a full physical image when incremental repair cannot establish correctness.
- Preserve simple reconnect behavior and define what a new session must rebuild. Specify an application mechanism for uncertain outcomes before optimizing failover latency.

**Evidence:** [Promotion and rejoin](architecture-analysis.md#1-wal-and-progress-boundaries), [client contract](user-experience.md#2-sql-sessions-and-unknown-outcomes).

## 2. Reject and check

PGiraffe's [replication constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) excludes this WAL transport and independently managed primary/standby policy. A centralized monitor is also an availability dependency: recovering data quorum does not restore automatic authority if the monitor is down. Keepers and read-write connection defaults demonstrate useful transitions, but they do not prove fencing under a stalled controller or enforce freshness on an existing session.

For PGiraffe, require a data-voter decision before publishing a leader and a local guard at the applicable write/read boundary. A monitor ACK count or candidate-priority flag does not substitute for safe voter-set changes. A primary-only success mode would change the client contract; make that change explicit if ever proposed.

**Evidence:** [Fencing limits](architecture-analysis.md#2-client-failover), [membership limits](architecture-analysis.md#4-live-membership), [commit policy differences](architecture-analysis.md#5-replication-modes-and-acknowledgements).

## 3. Comparisons and open questions

| Baseline or analogue | Distinction that matters |
| --- | --- |
| [BiHA](../../biha.md#3-three-different-thresholds) | Also uses native physical WAL, but integrates coordination with a preloaded extension and patched server. Its documented thresholds keep control votes and data durability separate. [Referees](../../biha.md#three-nodes-do-not-always-mean-three-data-copies) are a useful comparison to a monitor that stores no application WAL. |
| [Neon](../../neon.md#3-election-and-fencing) | Paxos-derived analogue. The safekeepers hold WAL and term/history evidence together. The pg_auto_failover monitor samples positions from servers that store the history. |
| [Open PolarDB X-Paxos](../../polardb.md#1-from-wal-to-a-consensus-entry) | Paxos-derived analogue. Its consensus log describes native WAL; [recovery checks committed progress](../../polardb.md#6-replay-and-rejoin). The pg_auto_failover replay check belongs to promotion rather than normal standby redo. |

Open for PGiraffe: What durable evidence certifies the inherited history before promotion? What keeps a live but isolated former primary from answering new requests when its controller stalls? What exact state transition restores an interrupted repair without losing local vote metadata? How will driver errors distinguish reconnection from uncertain operation results? The [experiment plans](experiments.md) test baseline effects that can inform these requirements.
