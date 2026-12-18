# rs-alireza/shahrah

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`ac057a6c7bf45395f33e74ff47d61486bd03ddfb`](https://github.com/rs-alireza/shahrah/tree/ac057a6c7bf45395f33e74ff47d61486bd03ddfb). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/rs-alireza--shahrah`. No upstream files changed.

## Architecture and active/optional path
Rust PG-wire sharding proxy, with optional OpenRaft topology coordination. Raft commands are `SetTopology(TOML)` and `KeyMoved(key)` for routing/cache invalidation; they are not PostgreSQL transactions or WAL. Proxy main conditionally starts the cluster from configuration; without it topology comes from a local file. [Payload](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/types.rs#L1-L29), [startup](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/main.rs#L263-L283). `Node::start` builds actual OpenRaft storage/network; a watcher adopts committed topology and moved-key notices. [Runtime](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/node.rs#L76-L119), [consumer](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/proxy/src/cluster.rs#L96-L156).

The local JSON durability image contains vote, ordered entries, purge boundary and FSM. Apply changes topology/membership and flushes before success; snapshots transfer that metadata. [Vote](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L154-L165), [apply](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L245-L294). However `flush` only writes a temp file and renames it: **no file/directory fsync**, so Figure 2 stable vote/log cannot be inferred from successful return under power loss. [Flush](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/crates/topology/src/store.rs#L77-L88). A repeated restart losing a vote is a concrete durability-risk precondition, not an experiment performed here.

SQL still routes to independent native PG backends, each with its own WAL/commit/MVCC. Consensus on routing does not replicate rows, fence a failed PG primary, or atomically commit cross-shard SQL. Raft membership/snapshot are proxy-control operations, not PG node bootstrap. No SQL ReadIndex or client deduplication follows from this metadata log. Q4/Q8–Q10/Q13–Q17: useful routing/control separation; Q1–Q3/Q19 data safety remains external. Deep source review includes exact OpenRaft0.9.25 callbacks, reset-to-empty on load/decode failure, and is_initialized as initialization status rather than authority. Relocation requires the first announcement but only warns when the final announcement fails. No Rust build/PG runtime test ran. Next: durable recovery and relocation-crash/stale-cache tests.

## Source/license boundary

- `rs-alireza/shahrah`: public source; license evidence: [LICENSE (MIT)](https://github.com/rs-alireza/shahrah/blob/ac057a6c7bf45395f33e74ff47d61486bd03ddfb/LICENSE).
