# Patroni: design takeaways for pgiraffe

English | [Русский](design-takeaways.ru.md)

Use Patroni as a [policy and recovery reference](#1-reuse). Reject the [native streaming dependency and proxy-only guarantees](#2-reject-and-check-risks) for the pgiraffe data plane. Define [explicit acceptance conditions](#3-open-questions) at the SQL and recovery boundaries.

## 1. Reuse

- Model authority, data durability, replay and client success as distinct state. Require both data eligibility and authority before admitting a writer.
- Before relaxing election evidence, ensure that the stronger data rule covers WAL acknowledged under the old rule. Interrupt each intermediate state and verify that restart reconstructs a safe transition.
- Treat fencing, route update and repair as independently observable events. Preserve the old timeline and membership evidence until repair succeeds. Provide a rebuild path and keep an explicit admission gate after the copy.
- Measure time to restore safe service separately from time to restore full redundancy. Record client success, visibility and surviving history separately.

**Sources:** [resolver evidence](architecture-analysis.md#data-eligibility-is-independent-of-dcs-elections), [original study](../../patroni.md#4-promotion-recovery-and-failure-test), [BiHA acceptance criteria](../../biha.md#acceptance-criteria-for-pgiraffe).

## 2. Reject and check risks

- Reject DCS consensus as a substitute for WAL consensus. The [project constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) requires Raft inter-node data transfer. General Patroni and its Raft backend use PostgreSQL transfer.
- Reject a lease, health endpoint or voter majority as a standalone certificate of a unique active SQL writer or a fresh SQL snapshot. A stalled controller or direct connection can outlive a routing decision.
- Reject an ACK or a recovered log as sufficient proof of durable votes or durable majority data. Inspect the exact dependency and crash boundary. The [0.3.8 test](experiments.md#1-prior-executed-results) applies only to its library artifact.
- Keep unlike baselines separate. [BiHA](../../biha.md#3-three-different-thresholds) documents thresholds around native streaming. [Neon](../../neon.md#1-wal-and-durability) replicates WAL in safekeepers; [PolarDB X-Paxos](../../polardb.md#2-from-follower-disk-to-committed-wal) ties consensus descriptors to physical flush.

**Sources:** project constraint and comparison studies above; [native and DCS boundaries](architecture-analysis.md#1-raft-log-and-postgresql-wal).

## 3. Open questions

1. Which committed history does a promoted node publish, and how does pgiraffe prevent native recovery from replaying beyond it?
2. Where can PostgreSQL enforce authority and publication before a new protected snapshot while preserving the semantics of an existing snapshot?
3. What read, transaction and retry guarantees remain when a client loses a COMMIT reply? Can the design resolve an operation identifier from the surviving history?
4. What evidence must a new member provide before it can count for a data ACK, vote in a new configuration or become primary?
5. What can one integrated package expose to distinguish missing authority, missing durable WAL, blocked replay and stale client routes?

**Sources:** [user and admin goals](../../../../project-principles.md), [research scope](../../../tasks.md#1-build-prioritized-inventories-and-an-architectural-survey-of-existing-raft-solutions), [planned tests](experiments.md).
