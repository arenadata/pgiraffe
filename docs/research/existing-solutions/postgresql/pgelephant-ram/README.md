# pgElephant/ram

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`be10315f3dd94f5492a26c596787b36d1410c2f6`](https://github.com/pgElephant/ram/tree/be10315f3dd94f5492a26c596787b36d1410c2f6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/pgElephant--ram`. No upstream files changed.

## Distinct revision, not the current pgraft engine
C `ramd` HA daemon plus a bundled older C/Go `pgraft`. This is a separate family member from [standalone pgraft](../pgelephant-pgraft/README.md): the bundled Go runtime uses **etcd MemoryStorage**, not the standalone persistent adapter. [Initialization](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L273-L302). Ready processing calls MemoryStorage SetHardState/Append, advances Raft and exposes state to C; `HardState.Vote` is incorrectly used there as the elected leader ID. A vote records whom this server voted for, not who won. [Ready](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/pgraft/src/pgraft_go.go#L1577-L1626).

ramd actually invokes SQL `pgraft_init/start/is_leader/get_leader/add_node` through libpq. Its failover trigger checks primary failure and a separate `ramd_cluster_has_quorum`; promotion continues after failure to stop replication, then calls the native PG action. [Adapter](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_pgraft.c#L155-L220), [trigger](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L53-L70), [promotion](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/ramd/src/ramd_failover.c#L212-L248). These calls do not place SQL/WAL into the Raft log or prove data eligibility.

Topology: volatile election/control history + native PG WAL and daemon metadata. A PG restart can erase election state, so Figure 2 durability is not supplied by the bundled MemoryStorage. Native sync replication settings, backup/basebackup and role orchestration remain separate; no WAL commit-index/replay/MVCC gate established. Membership RPC success does not prove PGDATA catch-up, and metadata snapshots are not physical backups. Client sockets/outcome/dedup and SQL ReadIndex remain outside the traced path.

Focused source review of build wiring, bundled storage/Ready, daemon adapter and failover. No build, author tests or privileged daemon scripts executed. Q4/Q8–Q10/Q13–Q17: useful family-version distinction and negative example of **vote versus leader** and **Raft versus daemon quorum**. Next: complete standalone/bundled diff, durable control store, candidate-data and fencing proof. No reliability certification.

## Source/license boundary

- `pgElephant/ram`: public source; license evidence: [LICENSE (MIT)](https://github.com/pgElephant/ram/blob/be10315f3dd94f5492a26c596787b36d1410c2f6/LICENSE).
