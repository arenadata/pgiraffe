# BiHA: seven short answers

English | [Русский](analysis-brief.ru.md)

The [survey questions](../analysis-questions.md) apply to the Enterprise 18.6.0 documentation. The data path is a **native physical streaming baseline**. The vendor identifies Raft concepts in elections; the internal protocol and patches are unverified.

1. **Raft and WAL:** Standbys report PostgreSQL write, flush and replay LSNs. Strict synchronous mode waits for the configured standby replies at COMMIT. There is no documented Raft commit or apply index for WAL. A divergent old primary needs heartbeat-only trim, rewind or reseed as applicable. [Details](architecture-analysis.md#1-wal-and-consensus-boundaries)
2. **Clients:** BiHA elects; optional `proxima` routes new write connections to `LEADER_RW`. The application or pool reconnects and restores session state. A lost COMMIT reply leaves the result unknown. [Details](architecture-analysis.md#2-client-operation-during-primary-change)
3. **Bootstrap:** `bihactl node add` takes a physical backup from the leader and retains WAL during the copy. The operator starts the node; PostgreSQL replays from the backup redo point and catches up. The slot contract across donor failure is unverified. [Details](architecture-analysis.md#3-initial-state-and-catch-up)
4. **Membership:** A new follower can start without a vote. The leader can grant voting later and remove a stopped node that has no children. Joint voting, crash recovery of changes and the exact activation point are unverified. [Details](architecture-analysis.md#4-live-membership)
5. **Replication:** PostgreSQL senders and receivers carry physical WAL. Default async mode has no remote COMMIT wait. Strict `ANY k` uses synchronous replication confirmations. Vendor `MIN` relaxes that requirement. Cascaded links remain async. [Details](architecture-analysis.md#5-replication-transport-and-commit-wait)
6. **Log unit:** PostgreSQL streams WAL bytes with LSNs; redo applies complete WAL records. BiHA documents election metadata on a separate control channel. The format, persistence and apply rules of any internal consensus entries are unknown. [Details](architecture-analysis.md#6-log-unit-producer-and-apply)
7. **Adoption:** Initialize Enterprise or migrate stock PostgreSQL to Enterprise before `bihactl cluster init --convert`. Add followers one at a time. Run the same warehouse transaction on the leader and check the order and stock on both followers. [Details](adoption.md)

**Sources:** [Original study: findings](../../biha.md#1-findings), [four architecture questions](../../biha.md#9-four-architecture-questions), [Enterprise replication settings](https://postgrespro.com/docs/enterprise/18/biha-administration#BIHA-CONFIGURATION-OF-REPLICATION).
