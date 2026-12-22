# pgElephant/pgraft

English | [Русский](README.ru.md)

pgraft embeds etcd Raft in a PostgreSQL extension. Its Raft group replicates an extension-owned key/value store and membership changes. It does not replicate application tables or control PostgreSQL WAL recovery.

- [Project overview](project-overview.md): purpose, programs, and source revisions.
- [Analysis brief](analysis-brief.md): seven short answers to the shared questions.
- [Architecture overview](architecture-overview.md): process layout and data path.
- [Architecture analysis](architecture-analysis.md#six-question-recheck): detailed answers and revision differences.
- [User experience](user-experience.md): endpoint selection, sessions, and uncertain write results.
- [Admin experience](admin-experience.md): installation, diagnosis, and recovery.
- [Design takeaways](design-takeaways.md): reuse, limits, and open issues.
- [Experiments](experiments.md): prior library result and proposed cluster tests.
- [Original study](../../pgelephant-pgraft.md): source review of `835bf392`.
- [Adoption](adoption.md): fresh installation, migration limits and the warehouse control.

## Prior deep review

The findings below apply to `bc816afe`. The [six-question recheck](architecture-analysis.md#six-question-recheck) identifies differences at `835bf392`, including the append-only Raft store, explicit Ready retry, and snapshots with KV state.

Deep recheck executed the exact etcd Ready lifecycle: withholding Advance does not redeliver Ready. The persistence-failure return has no explicit retry; the documented automatic retry assumption is invalid. See analysis and experiment artifacts.

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`bc816afee21018a6836356fcc8d2cbf44753be54`](https://github.com/pgElephant/pgraft/tree/bc816afee21018a6836356fcc8d2cbf44753be54). No upstream files changed.

## Architecture and actual scope

C PGXS extension plus a Go bridge to etcd Raft v3.6.0. Consensus covers its own entry/KV API. The worker has shared-memory access and starts at consistency, but no database connection/transaction. JSON KV apply is supported; non-JSON SQL apply is explicitly refused. The SPI code below that guard does not make arbitrary application tables replicated. [src/pgraft.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L199-L209) [src/pgraft_apply.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_apply.c#L70-L107)

```text
SQL extension API -> Go Propose -> etcd Raft Ready
 -> JSON persistence + peer messages -> C apply queue -> shared-memory KV
native PostgreSQL SQL/WAL remains a separate mechanism
```

## Persistence and library integration

The Ready path persists snapshot, entries and HardState before sending messages, then applies and advances. The JSON file writer syncs bytes and the parent directory after replacement. This is application-owned storage around `MemoryStorage`, not the complete etcd server persistence stack. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L395-L416)

**Recovery concern:** `NewPersistentStorage` logs any load/decode failure and continues with empty state. A voter that had already promised a term can therefore reopen without that state unless an independent admission fence stops it. Test corrupted/truncated state files with the remaining cluster live. On a Ready persistence failure, the code returns without Advance, but no explicit retry of the same captured Ready is visible in the loop; the actual etcd3.6.0 library harness confirms no redelivery until Advance; an explicit retry path is required. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L272-L318) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055)

## Commitment, apply and snapshot gap

A successful `Propose` means proposal submission, not commitment or SQL completion. For normal committed entries, Go enqueues work in C and advances its `appliedIndex` even when enqueue reports failure. The worker may skip a failed application. Thus this cursor is ahead of actual C effect completion and cannot safely certify a database snapshot. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L771-L796) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2131-L2182) [src/pgraft.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft.c#L639-L657)

Automatic snapshots call `CreateSnapshot(applied,&confState,nil)` and then compact. The snapshot contains no KV state bytes; receiving Ready advances the index without restoring the C store. The separate KV dump writes directly with fwrite/fclose, without atomic replacement/fsync in that function. Fault schedule: delay/drain-fail the C queue, trigger compaction, then install a snapshot on an empty recipient. Require equivalent keys and progress; metadata alone cannot recreate them. This is a source-derived integration gap, not an executed cluster failure. [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L2791-L2839) [src/pgraft_go.go](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_go.go#L1975-L2055) [src/pgraft_kv.c](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/src/pgraft_kv.c#L460-L508)

## Membership, PG and clients

Committed ConfChange/V2 entries are handed to the library's membership API. That does not coordinate native PostgreSQL synchronous standbys, WAL replay or promotion. No mandatory transaction publication/replay gate or physical repair is established. Follower SQL, if served by PG, is not automatically a linearizable read of this Raft API. No durable serial/result deduplication for arbitrary SQL was established.

## Validation and relevance

Source review plus an actual etcd3.6.0 Ready/Advance lifecycle harness; no PG extension build or PG integration test. The etcd library's full internals were not audited here. A correct library cannot repair missing FSM snapshot contents or premature application acknowledgements.

For Q4/Q8/Q9: independent storage and applied-state recovery need an atomic contract; for Q15: transfer the FSM, not only index/term/config; for Q16/Q17: this implementation does not supply the missing native-WAL commit/visibility boundary. Compare the related antioff copy separately; do not assume identical guards or fixes across forks.

## Source/license boundary

- `pgElephant/pgraft`: public source; license evidence: [LICENSE (MIT)](https://github.com/pgElephant/pgraft/blob/bc816afee21018a6836356fcc8d2cbf44753be54/LICENSE).
