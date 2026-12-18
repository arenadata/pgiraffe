# howlerops/orochi-db

English | [Русский](README.ru.md)

Deep recheck: normal backends cannot submit to the worker-local Raft node; all three decision wrappers hit the same process-local NULL guard. The executor continues with native participant commits. See the architecture analysis.

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`38f0228648b344829ce62b0a27286fe1067d66f2`](https://github.com/howlerops/orochi-db/tree/38f0228648b344829ce62b0a27286fe1067d66f2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/howlerops--orochi-db`. No upstream files changed.

## Build distinction and architecture
PG extension has a custom C Raft and separate Raft WAL/state files alongside native PG WAL. Intended object is **distributed transaction PREPARE/COMMIT/ABORT decisions**, not physical WAL bytes. Default Makefile links `raft_stubs.c`; full workers/integration require `RAFT_INTEGRATION`. Stubs return success for submit/wait and always leader. [Build switch](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/Makefile#L59-L66), [stub contract](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_stubs.c#L55-L91). Do not attribute optional code's guarantees to the default build.

Full worker creates a local Raft node and apply callback; callback updates transaction-status tracking and optional application callback. [Worker](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L201-L232), [apply](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_integration.c#L324-L377). Native PG participants execute SQL/prepare using their own WAL; a Raft decision is a second protocol, requiring atomic/recoverable linkage to each prepared transaction.

## Safety-relevant traced behavior
Leader commitment tests `term(N)==currentTerm` and ordered apply walks the committed prefix. Separate log persistence writes its own WAL and fsyncs, but reports errors only as warnings/void return. Term/vote persistence overwrites a file in place, fsyncs it and also returns void on failure: durable Figure 2 state cannot be inferred merely from proceeding RPC code. [Commit/apply](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L669-L722), [log write](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft_log.c#L481-L513), [hard state](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/consensus/raft.c#L1818-L1857).

Most consequential integration finding: `orochi_commit_distributed_transaction` **continues committing participants if Raft proposal fails or commit replication times out**; nonleader can also proceed locally. [Actual decision gate](https://github.com/howlerops/orochi-db/blob/38f0228648b344829ce62b0a27286fe1067d66f2/extensions/postgres/src/executor/distributed_executor.c#L1622-L1648). Therefore even the full optional path does not enforce 'durable quorum decision before participant commit'. Conditional crash scenario: participant commits after timeout without a recoverable quorum decision; a coordinator restart must resolve it from other durable evidence, which was not established here. This is source-derived, not a fault test.

## Boundaries and PGiraffe
Snapshots/compaction/read-index APIs exist in the custom engine; complete installation of transaction state, prepared-transaction recovery, joint-membership and SQL snapshot/read linkage were not established by this focused pass. Neither transaction-status counters nor control read index supply arbitrary SQL linearizability. Native WAL/MVCC/replay continue independently; no PG wire session migration/deduplication contract established.

No PGXS build or author tests (`pg_config` unavailable), no services started. Q1–Q4/Q8–Q10/Q13–Q17/Q19: relevant **decision-log architecture**, but default-stub selection and fail-open commit policy are essential limitations. Deep recheck also establishes that libpq peer RPCs reach normal backends and fail the worker-local NULL guard; the transaction tracker is process-local. Next: implement an actual backend/worker/RPC bridge, then assess fail-closed persistence/decision and in-doubt 2PC recovery. Not a substitute for WAL Raft.

## Source/license boundary

- `howlerops/orochi-db`: public source; license evidence: no root license file identified; permission/terms not established.
