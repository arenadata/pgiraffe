# Architectural takeaways for PGiraffe

English | [Русский](design-takeaways.ru.md)

Useful ideas, limitations and open questions for designing PGiraffe, drawn from the [dirac/pg-raft](README.md) review. Basis: inspected revision `c7e4fd01ad32cf56181e77d43352d74adfb33aef`.

## Entry format

| Category | What to record |
| --- | --- |
| 💡 Useful idea | A mechanism worth considering |
| ⚠️ Cost or risk | Maintenance, performance or recovery difficulties |
| 🚫 Unsuitable for us | A solution conflicting with a specific PGiraffe requirement; state the reason |
| ❓ Needs verification | A hypothesis, applicability claim or guarantee with insufficient evidence |

Each entry: **mechanism → benefit or problem for us → applicability → evidence**. Link to a detailed analysis, source or experiment result. Keep this format consistent across all reviewed projects.

## 💡 Hybrid replication: Raft delivery, native PostgreSQL receiving and replay

**Mechanism.** **Raft daemons deliver and agree on WAL between nodes; PostgreSQL receives and replays it locally through native mechanisms.** PG on a Raft follower is configured as a physical standby. Its walreceiver gets WAL from its own local `pg_raft_node` C++ replication server, which serves the permitted committed prefix. Walreceiver stores WAL in `pg_wal`; a separate startup/recovery process applies it through redo.

```text
Between nodes:  pg_raft_node ── Raft / WAL payload ──► pg_raft_node
Within a node:  local C++ sender → PG walreceiver → pg_wal → startup/recovery (redo)
```

**Benefit.** The hybrid reuses PostgreSQL's existing WAL receiving and physical replay mechanisms. The Raft commit barrier precedes the standby's input WAL stream: the daemon gates delivery while PG redo works natively, without checking quorum itself.

**Cost and applicability.** The design retains PG primary/standby roles and native physical WAL receiving. Our [product principles, §4](../../../../project-principles.md) rule out building the cluster on native PG replication; reuse of individual local mechanisms remains to be determined. Applying this approach to PGiraffe requires a separate architectural decision.

**Terminology.** A physical standby does not by itself imply synchronous replication. Dirac's Raft ACK does not wait for its PG redo; native SyncRep on the primary is a separate mechanism used in FUSE + `sync_rep`.

**Evidence:** [node and local connection diagram](project-overview.md#local-standby-source), [four replication stages](commit-barrier-analysis.md#replication-mechanism).
