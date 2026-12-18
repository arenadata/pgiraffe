# ssudarshaniitb/protectdb

English | [Русский](README.ru.md)

Deep recheck: the pinned tree omits the required Raft ledger header/implementation. Worker call order shows intended atomicity; actual ledger atomicity cannot be established from the available source. See the architecture analysis.

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`ab4f19d541955bc98aa0a7e36d20948d4ea32bc7`](https://github.com/ssudarshaniitb/protectdb/tree/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/ssudarshaniitb--protectdb`. No upstream files changed.

## Architecture

This integrates consensus before execution of SQL request batches in a modified PostgreSQL/BCDB engine. The coordinator links the vendored NuRaft library, not a new WAL replication implementation. The Raft log carries commands; each node executes them locally and generates its own PostgreSQL WAL. Physical WAL order is not the common consensus payload. [protectdb_modules/CMakeLists.txt](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/CMakeLists.txt#L9-L14) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395)

```text
client/gateway -> NuRaft SQL batch -> commit callback -> executor queue
 -> modified PG workers -> intended local PG commit + ledger/result (ledger source missing)
```

## Durable state and protocol boundary

The coordinator defaults Raft storage to `durable`; an explicit in-memory mode also exists. Durable state/config are serialized independently and replaced via write, fdatasync, rename and directory fsync. The segmented log has separate durable progress. Library correctness still depends on those callbacks completing under the required contract. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375) [protectdb_modules/src/durable_state_mgr.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/durable_state_mgr.cxx#L324-L365) [protectdb_modules/src/raft_storage_common.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/raft_storage_common.cxx#L96-L150)

The vendored vote handler uses the canonical last-term/last-index ordering and one-vote predicate. Election, AppendEntries and membership belong to NuRaft; a complete library/concurrency audit was not performed. Distinguish the library's reconfiguration protocol from §6's exact joint-consensus algorithm rather than assuming equivalence from the dependency name. [NuRaft/src/handle_vote.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/NuRaft/src/handle_vote.cxx#L334-L343)

## Commitment versus SQL completion

`pg_state_machine::commit` parses a committed request batch and enqueues it. The returned ACK contains request ID/log index; it is not itself proof that SQL execution finished. `last_commit_index()` returns the atomic intended durable-prefix cursor for redelivery; the missing SQL ledger implementation prevents end-to-end verification of its durable meaning. A separate result-wait API tracks completion. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L351-L395) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587-L655) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L658-L715)

The available `safe` mode call sites implement per-entry/item digest checks and request ledger startup/prefix recovery; the required ledger header/implementation is missing, so end-to-end durable applied recovery is not established. It also chooses blocking NuRaft append results rather than accepting an asynchronous placeholder. **Mode matters:** the CLI's apply-ledger default is `off`, although durable Raft storage defaults on. Never transfer safe-mode guarantees to every invocation. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L350-L375) [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

This is not “run arbitrary SQL identically on stock PG”. The fork changes worker execution and transaction paths; the native commit path includes BCDB ledger/failpoint handling. Deterministic sequence allocation, failures, volatile functions, DDL, child transactions and out-of-band PG access need separate coverage. A common request order alone does not establish deterministic SQL results. [safedb/src/backend/access/transam/xact.c](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/safedb/src/backend/access/transam/xact.c#L2236-L2268)

## Recovery, membership, reads and clients

Startup opens durable consensus state and invokes safe-mode ledger validation before Raft callbacks. These available call sites express replay/progress coordination; missing ledger implementation prevents verification of SQL atomicity, terminal recovery and redelivery. [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

Database snapshots are explicitly out of scope: `apply_snapshot`/`create_snapshot` keep metadata only, and the coordinator sets `snapshot_distance_=0`. A new node cannot acquire a complete PG database merely from this snapshot API. Do not enable compaction without a database-state installation protocol. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L587-L655) [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L1035-L1045) [protectdb_modules/src/protectdb_raft_db_coordinator.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/protectdb_raft_db_coordinator.cxx#L2170-L2250)

Recovered membership is compared with CLI member identities/endpoints; this is not evidence that arbitrary CLI replacement is a safe live membership change. Request IDs/result tokens and ledger call sites express retry machinery whose SQL side is unavailable, but unrestricted PG-driver session migration or exactly-once arbitrary SQL is not established by these paths. Fresh direct-PG reads also need their own authority/publication contract. [protectdb_modules/src/pg_state_machine.cxx](https://github.com/ssudarshaniitb/protectdb/blob/ab4f19d541955bc98aa0a7e36d20948d4ea32bc7/protectdb_modules/src/pg_state_machine.cxx#L658-L715)

## Validation and PGiraffe relevance

Focused local source review; no build, NuRaft cluster or modified-PG test was run. Existing durable storage and restart test sources are available but not counted as our results. The pinned modified PG cannot build as supplied because the ledger header/source required by its Makefile are absent; resolve that source boundary before SQL-mode tests.

For Q1–Q10 this is the command-log alternative to physical WAL; Q15 exposes the missing database snapshot; Q16/Q17 show that moving execution after agreement changes the integration problem and requires a different execution model. Prioritize crash after PG commit but before applied-prefix persistence, duplicate request replay, partial batch failure, failover while results are pending and nondeterministic SQL inputs. Existing native-WAL architecture cannot adopt this design without accepting the fork's SQL execution constraints.

## Source/license boundary

- `ssudarshaniitb/protectdb`: public source; license evidence: no root license file identified; permission/terms not established.
