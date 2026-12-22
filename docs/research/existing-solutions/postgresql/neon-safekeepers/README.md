# Neon Safekeepers

English | [Русский](README.ru.md)

Neon uses a Paxos-derived protocol to agree on a durable PostgreSQL WAL history outside compute. It is a comparison baseline for WAL consensus.

| Document | Scope |
| --- | --- |
| [Project overview](project-overview.md) | Components, scope, and evidence |
| [Analysis brief](analysis-brief.md) · [Adoption](adoption.md) | Seven short answers and the warehouse example |
| [Architecture overview](architecture-overview.md) | Data, feedback, and control paths |
| [Architecture analysis](architecture-analysis.md#six-architecture-questions) | Mechanisms and proof boundaries for all six questions |
| [User experience](user-experience.md) | Stable endpoint, session loss, and uncertain commits |
| [Admin experience](admin-experience.md) | Local setup, diagnosis, and recovery |
| [Design takeaways](design-takeaways.md) | What PGiraffe can reuse and what needs a different design |
| [Experiments](experiments.md) | Proposed fault checks and separate baseline results |

Original evidence: [Neon WAL consensus study](../../neon.md). Earlier focused findings follow.

**Deep recheck, 2026-12-18:** The acceptor restart path now includes startup syncfs and retry-before-write truncation; pull bootstrap follows synced temporary files, validation and durable directory publication. Quorum feedback reaches native SyncRep, while compute/pageserver publication, retention and full membership lifecycle remain partial.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

**Basis:** source review, 2026-12-18; [`fa504217c61bbcaf5c512d75830564541f917f8f`](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). No upstream files changed.

## Scope and log topology
**Paxos-derived WAL consensus analogue, not vanilla Raft.** Compute PostgreSQL runs walproposer; safekeepers retain raw physical WAL plus a durable control file with term/generation/history. Pageserver consumes committed WAL and materializes page history. No second replicated SQL-command payload log: consensus operates on WAL byte history/LSNs and term boundaries. This dossier adds pinned-source evidence to [the colleague's Neon study](../../neon.md).

```text
SQL compute -> WAL proposer -> safekeeper WAL quorum + control metadata
                                           -> committed WAL -> pageserver
```

## Traced election/append/commit path
Vote request flushes already received WAL, then persists a higher term **before** granting the vote; it returns flushed LSN and term history. ProposerElected cross-checks the highest common history point, refuses to truncate committed WAL and then truncates the incompatible **WAL storage** suffix. Safekeepers are not PG SQL executors with dirty heap pages. [Vote](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [history agreement](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1166), [truncate boundary](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1175-L1205).

Append rejects mismatched generation/term and nonsequential writes, writes WAL and flushes before a required-flush response. Batched no-flush ingestion exists; feedback is based on actual flush progress, not mere receipt. [Append](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1293-L1326), [write/flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1348-L1374). Control persistence uses durable rename and a configurable no-sync mode, so deployment/test flags matter. [Control store](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

Walproposer's quorum position ignores acknowledgements that have not reached the current term-start LSN. Generation-based joint configuration computes each set's quorum position and takes the minimum when both exist. This is meaningful §5.4.2/§6-like integration evidence, not proof of protocol identity with Raft. [Quorum calculation](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035). Normal safekeeper WAL serving is capped by commit LSN; recovery serving can use flush LSN. [Serving boundary](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## PG boundary, repair and clients
Consensus durability is not SQL execution on safekeepers. Compute executes SQL before WAL agreement; pageserver recovery/materialization is downstream of committed WAL. The recheck below traces walproposer feedback and normal primary COMMIT/ProcArray ordering. **Complete SQL-read, cancellation/settings and crash-recovery semantics remain open**; execution before agreement does not imply MVCC publication before agreement. Safekeeper suffix truncation avoids heap undo there; restoring/replacing compute and retrieving a basebackup is a separate lifecycle. Term history is consensus history, distinct from PostgreSQL TLI alone.

Membership generation/history and horizon retention replace a simple fixed-node mental model. Raft InstallSnapshot of SQL state is not the bootstrap mechanism. Client connection/proxy migration and idempotent retry are separate from accepted WAL; a lost COMMIT response remains ambiguous without application identity/outcome handling.

## Verification and relevance
Source review includes vote/elected/append, normal SyncRep feedback, startup syncfs, interrupted truncation and acceptor pull installation. No Rust/patched-PG build, author tests or Neon services were run. Full compute/pageserver publication, generation changes and retention failure paths remain partial.

Q1–Q4/Q8–Q10/Q13–Q17/Q19: highly useful **WAL + metadata**, durable-before-vote, term-history recovery, current-term threshold and separate committed materialization design. It does not show that a stock physical standby can safely undo arbitrarily replayed WAL by truncating its file.

## Recheck: quorum feedback reaches native synchronous COMMIT

`walprop_pg_process_safekeeper_feedback` maps quorum `commitLsn` to both write/flush feedback; pageserver `disk_consistent_lsn` supplies apply feedback. It calls exported `ProcessStandbyReply`, which updates walsender state and invokes `SyncRepReleaseWaiters`. Promotion configures `synchronous_standby_names=walproposer`. Thus the normal SQL commit wait is **native SyncRep fed by a synthetic quorum standby**, not a new SQL FSM. [Feedback](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [configuration](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105), [native receiver](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/walsender.c#L2109-L2190).

The exact PG16 gitlink is `a42351fcd41ea01edede1daed65f651e838988fc`; three dependency files were fetched at that revision, without initializing every submodule. Its `RecordTransactionCommit` waits before `ProcArrayEndTransaction`, so “compute executes SQL first” must not be read as “ordinary synchronous primary reads see it before quorum”. [Wait](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1504-L1515), [publication](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L2261-L2291). Cancellation/settings, crash replacement and pageserver/SQL-read semantics still need separate proofs; see [native boundaries](../pg-integration-boundaries.md).

## Source/license boundary

- `neondatabase/neon`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/LICENSE).
