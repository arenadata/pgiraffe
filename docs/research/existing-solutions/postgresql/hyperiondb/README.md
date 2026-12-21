# hyperiondb/hyperiondb


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`e19a55a1a0aa52dbe52fcc5c6bf8438403403f77`](https://github.com/hyperiondb/hyperiondb/tree/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/hyperiondb--hyperiondb`. No upstream files changed.

**Update 2026-12-18:** Traced persistent decision/snapshot restart and supervisor adoption/timeline-rejoin paths. OpenRaft0.9.25 follower-revert feature uses warning instead of a build-dependent debug assertion; it does not repair PG history. Candidate ancestry and old-session/paused-worker fencing remain partial; no pgrx/PG test.

## Finding and scope
A pgrx extension (`pg_replica` 0.7.7) embeds OpenRaft 0.9.25 as a **primary-election control plane**. The replicated command is `Decision {seq, primary}`, not WAL or SQL. Raft leader and chosen PostgreSQL primary can differ. This is a separate durable control log plus native physical streaming WAL; no WAL commit-index gate is introduced. Source review; no Rust/pgrx build or PG integration test executed.

```text
peer gossip (LSN, recovery, sequence) -> Raft decision -> local supervisor
SQL -> PostgreSQL primary WAL -> physical standbys -> native synchronous ACK
Raft JSON log/vote + JSON FSM decision -> metadata snapshots (not PG backup)
```

## Execution and durability
`Raft::new` actually receives the persistent adapters, with 250 ms heartbeats and 1000–2000 ms elections; snapshots retain no preceding logs. [Construction](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/raft_node.rs#L53-L85). `save_vote`, committed progress and append serialize state; log completion is reported only after persistence. FSM decision and last-applied/membership are persisted before publishing to the supervisor. Atomic publication checks file sync, rename and directory sync; corrupt existing state panics rather than silently bootstrapping. [Log](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154), [apply/install](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L302), [restart/fsync](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L338-L370).

The snapshot serializes only the control FSM and membership. Installing it publishes the primary decision; it does not install PostgreSQL pages. The supplied peers initialize voters; this review did not establish an operational dynamic-membership workflow. The OpenRaft dependency includes `loosen-follower-log-revert`; library election/commit guarantees were not independently audited. [Snapshot](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L191-L222), [dependency/features](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L1-L42).

## PostgreSQL boundary
Leader selection probes live nodes and chooses the largest scalar LSN, with primary and node-ID tie-breaks. The decision carries neither a WAL durability certificate nor timeline ancestry. A majority of live observations is required before proposing. [Selection](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L452), [payload/order](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L37-L76). This differs from Raft §5.4 log-freshness voting: OpenRaft protects the **decision log**, while the integration must separately establish the safety of the selected **data history**.

The supervisor uses recent peer contacts (1200 ms window) as its authority check. It preserves synchronous settings while losing authority, fences first, configures `synchronous_standby_names`, then unfences; the code explicitly avoids clearing synchronous names while commits are waiting. Fencing is `ALTER SYSTEM default_transaction_read_only=on`, not a transaction-level generation check. [Authority](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L455-L477), [configuration order](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L635-L713). Native SQL execution, MVCC visibility and replay remain PostgreSQL's; during the normal synchronous COMMIT wait, the transaction remains in ProcArray and retains locks. Cancellation, disabled/relaxed sync settings and crash recovery require separate treatment ([native PG ordering](../pg-integration-boundaries.md)). Session `synchronous_commit` overrides and cancellation need an explicit policy.

## Failure, recovery and client limits
A concrete unverified scenario: an existing read-write transaction survives the default-read-only change after isolation; no per-commit fencing token was found in these nine Rust modules. The new primary decision alone therefore does not prove that the old primary has stopped writes. A frozen supervisor also requires the configured external deadman watchdog. This is a proof obligation, not a reproduced split brain. Timeline history is used for detecting divergent rejoin (`diverged`), but not in `choose_primary`; a higher numeric LSN across unrelated histories is not evidence of containing every acknowledged transaction. Rejoin is delegated to a configured script, not Raft snapshot installation. [Configuration/operational contracts](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/config.rs#L91-L148), [divergence](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/failover.rs#L59-L76).

No PG-wire session migration, serial-number deduplication or SQL ReadIndex barrier was established. The client must reconnect and resolve unknown transaction outcomes. A contact lease is not by itself the §8 linearizable-read procedure, especially for existing repeatable-read snapshots.

## Source/license boundary

- `hyperiondb/hyperiondb`: public source; license evidence: [LICENCE (AGPL-3.0)](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/LICENCE).

**Helper source recheck:** shipped rejoin/watchdog helpers are now traced. Inplace stop failure is ignored; failed rewind can enter destructive reclone; final start failure may be masked by logging. Watchdog attempts read-only/reload, with no confirmed process/backend fence. Deployed helper settings remain unknown. [Trace](architecture-analysis.md).
