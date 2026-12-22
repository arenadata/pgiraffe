# neondatabase/neon

**Independent recheck:** clarified cancel/COMMIT semantics, basebackup-LSN validation against selected history and the all-online condition on the main bootstrap-sync path. The term boundary does not require a separate native WAL no-op. Retention hold was traced with an early cleanup boundary before context construction. [Chains and conditions](commit-barrier-analysis.md).

**Deep recheck, 2026-12-18:** The acceptor restart path now includes startup syncfs and retry-before-write truncation; pull bootstrap follows synced temporary files, validation and durable directory publication. Quorum feedback reaches native SyncRep, while compute/pageserver publication, retention and full membership lifecycle remain partial.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`fa504217c61bbcaf5c512d75830564541f917f8f`](https://github.com/neondatabase/neon/tree/fa504217c61bbcaf5c512d75830564541f917f8f). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/neondatabase--neon`. No upstream files changed.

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
Consensus durability is not SQL execution on safekeepers. Compute executes SQL before WAL agreement; pageserver recovery/materialization is downstream of committed WAL. The recheck below traces walproposer feedback and normal primary COMMIT/ProcArray ordering. **Complete SQL-read, role-change and crash-recovery composition remains open**; execution before agreement does not imply MVCC publication before agreement. Safekeeper suffix truncation avoids heap undo there; restoring/replacing compute and retrieving a basebackup is a separate lifecycle. Term history is consensus history, distinct from PostgreSQL TLI alone.

Membership generation/history and horizon retention replace a simple fixed-node mental model. Raft InstallSnapshot of SQL state is not the bootstrap mechanism. Client connection/proxy migration and idempotent retry are separate from accepted WAL; a lost COMMIT response remains ambiguous without application identity/outcome handling.

## Verification and relevance
Source review includes vote/elected/append, normal SyncRep feedback, startup syncfs, interrupted truncation and acceptor pull installation. No Rust/patched-PG build, author tests or Neon services were run. Full compute/pageserver publication, generation changes and retention failure paths remain partial.

Q1–Q4/Q8–Q10/Q13–Q17/Q19: highly useful **WAL + metadata**, durable-before-vote, term-history recovery, current-term threshold and separate committed materialization design. It does not show that a stock physical standby can safely undo arbitrarily replayed WAL by truncating its file.

## Recheck: quorum feedback reaches native synchronous COMMIT

`walprop_pg_process_safekeeper_feedback` maps quorum `commitLsn` to both write/flush feedback; pageserver `disk_consistent_lsn` supplies apply feedback. It calls exported `ProcessStandbyReply`, which updates walsender state and invokes `SyncRepReleaseWaiters`. Promotion configures `synchronous_standby_names=walproposer`. Thus the normal SQL commit wait is **native SyncRep fed by a synthetic quorum standby**, not a new SQL FSM. [Feedback](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [configuration](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105), [native receiver](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/replication/walsender.c#L2109-L2190).

The exact PG16 gitlink is `a42351fcd41ea01edede1daed65f651e838988fc`; the earlier pass fetched three files; the current review uses a separate complete copy of that dependency without changing the original gitlinks. Its `RecordTransactionCommit` waits before `ProcArrayEndTransaction`, so “compute executes SQL first” must not be read as “ordinary synchronous primary reads see it before quorum”. [Wait](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L1504-L1515), [publication](https://github.com/neondatabase/postgres/blob/a42351fcd41ea01edede1daed65f651e838988fc/src/backend/access/transam/xact.c#L2261-L2291). The current review also traces cancellation/settings, compute bootstrap and pageserver publication; full SQL-read authority composition remains open; see [native boundaries](../pg-integration-boundaries.md).

## Source/license boundary

- `neondatabase/neon`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/LICENSE).

## Expanded dossier: static review, 2026-12-22

RU/EN pairs follow the shared six-question framework and product principles. This is source analysis; no new builds/tests/experiments ran. Earlier artifacts/dates retain their scope.

**Neon separates PostgreSQL compute from WAL consensus and page storage.** Walproposer sends physical WAL to safekeepers; their Paxos-derived protocol selects history and supplies a quorum LSN. Pageserver consumes the permitted stream and stores page versions; on the configured synchronous path native SyncRep connects SQL COMMIT to quorum feedback. This is not a one-to-one implementation of Raft Figure 2.

- [project-overview](project-overview.md)
- [analysis-brief](analysis-brief.md)
- [architecture-overview](architecture-overview.md)
- [architecture-analysis](architecture-analysis.md)
- [commit-barrier-analysis](commit-barrier-analysis.md)
- [source-verification](source-verification.md)
- [user-experience](user-experience.md)
- [admin-experience](admin-experience.md)
- [design-takeaways](design-takeaways.md)
