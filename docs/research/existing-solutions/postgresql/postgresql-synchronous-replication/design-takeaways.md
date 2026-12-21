# PostgreSQL synchronous physical replication: design takeaways

English | [Русский](design-takeaways.ru.md)

Use native PostgreSQL to measure the cost of a remote durable copy. Preserve the distinctions between local durability, remote durability, redo, SQL visibility and writer authority in any PGiraffe design.

## 1. Reuse and reject

**Proposal.** Assess local WAL generation, physical redo, page write rules, backup and rewind as separate points of reuse. Use LSNs for local progress. Identify the history before comparing LSNs from different nodes. Treat wait notifications as signals to check the required position and authority. The [project constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft) requires Raft for inter-node replication, so native streaming remains a comparator.

**Reject as guarantees.** A SyncRep return is not proof of a committed Raft prefix. A remote flush is not permission to promote. Selecting a writable endpoint does not fence another writer. Clearing a wait must not publish SQL results, logical output or prepared outcomes without the required history evidence. The [executed checks](experiments.md#1-prior-executed-checks) show why each output needs its own check.

## 2. Compare the closest mechanisms

| System | Distinction from native PostgreSQL | Evidence boundary |
| --- | --- | --- |
| [BiHA](../../biha.md#3-three-different-thresholds) | Integrated HA adds election and write-admission thresholds to native-style SyncRep. A vote need not be a data copy. | Vendor documentation; [membership and referee modes](../../biha.md#5-membership-and-referees) do not establish atomic transitions or full fencing internals. |
| [Neon safekeepers](../../neon.md#1-wal-and-durability) | Paxos-derived WAL consensus uses term and history with durable acknowledgements. The proposer maps quorum progress into PostgreSQL feedback, and the safekeeper caps its ordinary pageserver stream at commit. | Verified in the pinned [feedback and stream path](../../neon.md#2-sql-and-page-server-progress). Stream eligibility is separate from application and visibility. |
| [Open PolarDB X-Paxos](../../polardb.md#1-from-wal-to-a-consensus-entry) | WAL moves separately; the consensus log carries descriptors for flushed WAL positions. Commitment feeds the core flush path and limits WAL consumption. | Verified [descriptor and flush](../../polardb.md#2-from-follower-disk-to-committed-wal) and [replay/rejoin](../../polardb.md#6-replay-and-rejoin) paths; metadata durability and divergent data files need separate evidence. |

## 3. Open questions for PGiraffe

1. Which core paths must gate publication for MVCC, logical output and two-phase outcomes? A changed client wait alone is insufficient.
2. How does promotion prove an inherited WAL prefix before opening writes or serving a fresh read?
3. What aligns a physical backup with a committed history, and when can its recipient vote?
4. Which former-primary states permit safe rewind, and which require replacement from a trusted copy?
5. What latency and throughput come from remote durability alone under the [fixed comparison contract](experiments.md#2-planned-latency-baseline)?
