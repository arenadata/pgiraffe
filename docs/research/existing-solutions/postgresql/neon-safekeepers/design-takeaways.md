# Neon Safekeepers: design takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

Reuse Neon's separation of durable WAL, authority, and apply frontiers. PGiraffe still needs its own PostgreSQL replay and page-repair rules because its nodes retain local data files.

## 1. Reuse

- Count durable complete-record ACKs on the selected history. Keep term history separate from raw WAL positions. Verify common ancestry before accepting a new suffix.
- Track local head, durable ACK, quorum commit, applied progress, and persisted materialization separately. Let ordinary recovery consume only the committed prefix.
- Model member catch-up and voter admission as separate transitions. Persist the transition and check both sets during a joint configuration.
- Convey a stable service address to the client and document session loss and uncertain outcomes independently of WAL commitment.

**Sources:** [Barriers](architecture-analysis.md#1-wal-head-commit-and-apply), [membership](architecture-analysis.md#4-membership-change), [client behavior](user-experience.md), and [original recovery example](../../neon.md#6-failure-example-and-reuse).

## 2. Risks and rejected assumptions

- Reject the assumption that truncating WAL repairs a PostgreSQL data directory. Prevent rejected page writes or keep the evidence necessary to rewind or rebuild. Compare [Neon's local-file implications](../../neon.md#7-what-changes-with-local-postgresql-data-files) with [PolarDB's page-write checks](../../polardb.md#3-sql-visibility-and-page-writes).
- Reject a synthetic SyncRep reply as the complete authority or visibility contract. Cancellation, disabled waits, fixed snapshots, new snapshots, and recovery each require a defined boundary. Compare the [native SyncRep baseline](../experiments/native-syncrep-boundaries.md#setup-and-outcome).
- Treat BiHA and open PolarDB as separate baselines. [BiHA vendor documentation](../../biha.md#3-three-different-thresholds) describes physical streaming and separate decision thresholds; it does not expose a source-verified ACK implementation. [Open PolarDB](../../polardb.md#1-from-wal-to-a-consensus-entry) relates WAL to X-Paxos entries and keeps local pages. [Dirac](../dirac-pg-raft/README.md#finding-and-scope) is the corresponding direct Raft comparison with a separate WAL-operation ledger.
- Do not assume a broker, external voters, a controller, and a page server fit the [compact packaging goal](../../../../project-principles.md#3-another-significant-priority-simple-deployment-and-administration). Reuse the contracts before adopting the deployment.

## 3. Open questions

1. What core check binds each fresh SQL snapshot to a quorum-authorized history?
2. Which WAL and page writes must PGiraffe stop before quorum, and which rejoin paths can safely repair an old primary?
3. How will backup pin its history through a membership change and continue gap-free after retention advances?
4. Which guarantees require core changes beyond [Neon's feedback hook](../../neon.md#8-extension-or-core), without using native inter-node PostgreSQL replication?
5. What latency and recovery cost do these stronger guarantees add? Measure against the [native physical replication baseline](../../postgresql-synchronous-replication.md) only as a control.

**Sources:** [PGiraffe architecture constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) and [proposed checks](experiments.md).
