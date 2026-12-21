# BiHA project overview

English | [Русский](project-overview.ru.md)

BiHA packages automatic leader election and physical streaming replication in Postgres Pro Enterprise. The preloaded `biha` extension, background worker and core patches manage PostgreSQL roles and replication settings. The `bihactl` command prepares nodes. Optional `proxima` routes client connections to the current write-ready leader. See the [component diagram](architecture-overview.md).

## 1. Scope

The reference topology has three full data nodes in one segment. Each node can vote and can become leader. The two followers receive WAL directly from the leader. A plain referee can vote but cannot store user WAL or become leader. A WAL-bearing referee can store WAL but cannot become leader. Cascading changes the data paths. In a multi-segment cluster, transferring the leader role between segments requires manual action. See [replication modes](architecture-analysis.md#5-replication-transport-and-commit-wait) and [operating procedures](admin-experience.md).

**Sources:** [Enterprise architecture and topology](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ARCHITECTURE), [original study: membership and referees](../../biha.md#5-membership-and-referees).

## 2. Evidence and design relevance

**Vendor documentation** identifies Raft concepts for terms and election quorum. It describes transaction durability through separate streaming acknowledgement settings. It does not disclose the vote persistence order, a Raft data log, or a consensus-controlled PostgreSQL replay boundary. The original study cites [verified upstream cancellation behavior](../../biha.md#3-three-different-thresholds) separately; that source does not establish BiHA behavior.

BiHA is a packaging, failover and native streaming baseline. The [pgiraffe replication constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) requires Raft modules to implement inter-node log transfer. See the [design comparison](design-takeaways.md).

**Sources:** [Enterprise product description](https://postgrespro.com/docs/enterprise/18/biha-solution#BIHA-SOLUTION), [election description](https://postgrespro.com/docs/enterprise/18/biha-architecture#BIHA-ELECTIONS), [closed implementation boundary](../closed-implementation-boundaries.md).
