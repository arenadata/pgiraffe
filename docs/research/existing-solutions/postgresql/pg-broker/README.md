# justusepostgres/pg_broker

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`ea01126292720fd5376f5f1e67f2547c74613f37`](https://github.com/justusepostgres/pg_broker/tree/ea01126292720fd5376f5f1e67f2547c74613f37). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/justusepostgres--pg_broker`. No upstream files changed.

## Architecture and wiring

Optional Rust OpenRaft 0.9.25 log-storage/application adapters over local PostgreSQL SQL functions. Raft entries are broker commands, not native WAL bytes. PostgreSQL WAL persists the SQL tables and broker effects locally. The gateway Cargo manifest does not depend on broker-cluster; no Raft::new network runtime was found in the gateway/adapter paths. This is a storage/apply building block, not a deployed consensus broker. The pinned control file defaults to SQL 0.2.0, correcting the initial profile’s default-0.1.7 description.

[crates/cluster/Cargo.toml](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/Cargo.toml#L1-L17) [crates/gateway/Cargo.toml](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/gateway/Cargo.toml#L1-L17) [crates/extension/pg_broker.control](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/pg_broker.control#L1-L4)

## Durability and ownership

Vote operations use a PG transaction with synchronous_commit=on, reject recovery/fsync-off/full_page_writes-off, wait for COMMIT confirmation and discard ambiguously committed/cancelled pool connections. Owner epochs fence old local adapter instances; they are not distributed leases or proof of a winning leader. save_vote checks OpenRaft partial ordering and a SQL CAS revision. Append calls LogFlushed only after the SQL operation completes. That implements a local storage callback, not a remote quorum.

[crates/cluster/src/votes.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L15-L45) [crates/cluster/src/votes.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/votes.rs#L171-L190) [crates/cluster/src/storage.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/storage.rs#L63-L140)

## Apply, snapshot and gaps

The SQL apply function locks owner state, requires the exact next locally committed LogId, reads its actual stored payload, applies the broker append and updates applied/membership/result in the same transaction. Retrying the latest confirmed ID returns the saved result. Later migrations extend this base; do not assume arbitrary SQL is covered. Local paged snapshot capture and synced file publication exist, but snapshot.rs explicitly does not implement RaftSnapshotBuilder/install. A durable file is not voter admission or a database restore protocol.

[crates/extension/sql/pg_broker--0.1.11--0.1.12.sql](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/extension/sql/pg_broker--0.1.11--0.1.12.sql#L40-L100) [crates/cluster/src/application.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L193-L205) [crates/cluster/src/snapshot.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot.rs#L1-L50) [crates/cluster/src/snapshot_file.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/snapshot_file.rs#L83-L101)

## Assessment and validation

Figure 2 election/replication and §6 membership safety cannot be audited as a running integration because the networking/FSM traits are incomplete. Native PG COMMIT is reused as persistence for Raft storage, not gated for all user transactions. No transparent PG session failover or general exactly-once SQL guarantee follows. Source review only; no Rust build or PG extension runtime test was run, and upstream test logs were not rerun. Useful for Q4/Q8/Q9 and Q15–Q17: local ownership, cancellation-safe COMMIT confirmation and atomic effect/progress. Next tests: unknown COMMIT followed by retry, old-owner writes, purge before apply, snapshot install and restart with the full missing runtime.

[crates/cluster/src/application.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/application.rs#L1-L7) [crates/cluster/src/journal.rs](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/crates/cluster/src/journal.rs#L118-L134)

## Source/license boundary

- `justusepostgres/pg_broker`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/justusepostgres/pg_broker/blob/ea01126292720fd5376f5f1e67f2547c74613f37/LICENSE).
