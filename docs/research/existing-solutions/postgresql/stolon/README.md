# sorintlab/stolon


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`bcea7a7548d5e2af95025cefbfd526f98c15b5e6`](https://github.com/sorintlab/stolon/tree/bcea7a7548d5e2af95025cefbfd526f98c15b5e6). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/sorintlab--stolon`. No upstream files changed.

**Update 2026-12-18:** Traced old+new sync-set convergence, reported/spec eligibility and strict placeholder. Keeper GetClusterData failure returns without a stop in that branch; proxy timeout closes managed connections. Direct clients and paused-host authority require separate deployment assumptions. No distributed/author tests run.

## Architecture and source boundary
External HA orchestration: an elected sentinel publishes cluster desired state to a store; keepers operate PostgreSQL; proxies route to the designated master. With etcd/Consul the **external store's Raft** protects metadata. Kubernetes is another supported store path and should not be called an embedded Stolon Raft implementation. PostgreSQL SQL/WAL are separate from store consensus.

The etcdv3 adapter performs revision-CAS transactions and uses leased `concurrency.Election` for sentinel leadership. [CAS](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120), [election](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L194-L219). Thus log/vote/current-term commit/snapshots of the DCS are backend responsibilities; no evidence here of a separate Stolon WAL consensus engine. PG uses physical streaming, sync settings, slots, promotion, rewind/basebackup.

## Actual data and failover path
SQL -> native PG execution/page changes/WAL -> native replication -> optional sync wait -> normal primary MVCC publication. Sentinel validates health/timeline and lag, then synchronous mode limits a replacement to the intersection of reported and specified synchronous standbys. [Standby ordering/admission](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L702-L730), [sync selection](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040). The DCS's majority is not the PostgreSQL data majority; candidate safety depends on this extra policy and completed sync-list transitions.

Keeper can restrict normal-user HBA access after a restart until configured sync standbys are in sync, then invokes native promotion and manages replication slots. This is a startup admission measure, not a per-record Raft commit barrier. [Keeper path](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1512-L1549). Physical standby replay has no DCS commit gate; normal synchronous primary MVCC publication waits before ProcArray removal. Physical changes, primary visibility and standby visibility must be analyzed separately ([details](../pg-integration-boundaries.md)). Rejoin explicitly distinguishes rewind and full resync when required WAL is unavailable. [Repair](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1343-L1365).

## Fencing, membership and clients
Proxy's independent timeout path removes its destination and closes connections when cluster checks stall. This fences **proxy traffic**, not every direct client port or paused old primary; a complete deployment proof must establish keeper stop behavior and network access policy. [Timeout](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335). No transparent continuation of in-flight SQL transaction or serial-number deduplication is established. Membership of etcd/Consul, keeper metadata, synchronous participants and physical base-copy population are distinct operations. Backend snapshots do not install PGDATA.

## Source/license boundary

- `sorintlab/stolon`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/LICENSE).
