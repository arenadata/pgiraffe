# polardb/PolarDB-for-PostgreSQL

**Independent recheck:** established current-term `kNop`/commit guards and the serialized membership protocol. Descriptor sync was traced to GUC-dependent `pg_fsync`; ordinary cancellation does not end `flush=true` COMMIT waiting as SyncRep would. Missing term/vote durable sync was reconfirmed. [Chains and conditions](commit-barrier-analysis.md).

**Deep recheck, 2026-12-18:** The normal durable-WAL-to-descriptor ACK chain is source traced. Critical correction: term/vote metadata flush has no fsync on the inspected ordinary-filesystem path; detected write errors abort. Alternate modes and full repair/bootstrap still require deeper validation.

**Deep-review correction:** term/vote metadata `flush` writes and closes without fsync; detected I/O errors abort. Durable-before-vote is missing on this ordinary-filesystem path; the source-derived power-loss schedule is not runtime reproduced. [Trace](architecture-analysis.md).

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`92b47e57851bb29b58d3b5afb6c44751588122be`](https://github.com/polardb/PolarDB-for-PostgreSQL/tree/92b47e57851bb29b58d3b5afb6c44751588122be). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/polardb--PolarDB-for-PostgreSQL`. No upstream files changed.

## Scope: public X-Paxos/DMA line
This public branch includes a vendored X-Paxos engine and deep PostgreSQL DMA hooks. It is not the closed Enterprise shared-storage Parallel Raft product. Preserve that distinction and [the colleague's PolarDB study](../../polardb.md). Focused source review, no patched-PG/libconsensus build, tests or services.

## WAL plus consensus position log
`ConsensusLogEntry` stores term/index/op plus **LSN/timeline**, optional variable payload/offset and CRC. `ConsensusMetaHeader` records term/vote/configuration/commit/purge. Physical PG WAL remains separate. [Representation](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/include/polar_dma/consensus_log.h#L31-L86). The consensus process acquires the WAL-term lock, verifies leadership and appends the newly flushed WAL point to X-Paxos; consensus index and LSN are therefore distinct coordinates. [Actual append path](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1338-L1415).

On the writable DMA data-node path, native `XLogFlush` calls `polar_dma_xlog_commit`. It waits for consensus through `ConsensusWaitForLSN(record,true)` in a critical section; on failed wait it exits rather than acknowledging/aborting as though the distributed outcome were known. [Wait/error policy](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13789-L13828), [call sites](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L2960-L2987). This is a material core modification, not a synchronous_standby_names setting.

## Recovery/promotion boundary
Streaming recovery contains consensus wait/state changes; local/archive has separate checkpoint/initialization branches. The state machine tracks consensus committed/received positions and timeline, shuts down receiver on leader changes, and truncates WAL on divergence. Promotion waits through the necessary consensus boundary; minRecoveryPoint is aligned to the committed pointer. [Divergence](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13335-L13399), [promotion gate](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xlog.c#L13404-L13471). These hooks show why repair/promotion cannot be inferred merely from a Raft library callback. They are not a proof that every speculative page/visibility path is safe; that requires a complete recovery/publication audit.

Native WAL generation, walsender/receiver and recovery are modified/reused; SQL executes before physical WAL exists. Consensus payload is primarily position metadata, not duplicate full WAL, so **a position ACK must be linked to durable corresponding bytes on each counted member**. The normal coupling is traced below; the deep trace establishes missing term/vote metadata fsync, while alternate modes and state transitions remain partial. A numeric consensus index is not interchangeable with LSN/TLI.

## Lifecycle, clients and PGiraffe
Engine exposes membership/learners and purge metadata, but PG base-copy bootstrap, retention, full restart and rewind/data-tail repair remain separate protocols to trace. Do not equate X-Paxos behavior with Figure 2 current-term/joint consensus without inspecting the variant. No SQL request serial deduplication/session migration or complete linearizable-read contract established in this pass.

Q1–Q4/Q8–Q10/Q13–Q17/Q19: a public example of PG WAL plus a separate consensus-position log with core flush/recovery hooks. The normal follower byte/descriptor ACK coupling is traced; term/vote durable sync is missing in the inspected metadata path. Remaining: alternate append modes, complete ancestry/repair/bootstrap, all publication variants and client outcomes. No reliability ranking or full engine certification follows.

## Recheck: concrete coupling of position entries to WAL bytes

The normal follower append chain is visible: `XLogWalRcvFlush` fsyncs WAL, then publishes `ConsensusSetXLogFlushedLSN`; the X-Paxos batch adapter calls `ConsensusLOGAppend(...,flush=false,check_lsn=true)` and finally `ConsensusLOGFlush`. `ConsensusLOGAppend` waits for local physical term/LSN/timeline before accepting the descriptor. Batch append failure stops processing; flush failure aborts. The engine returns the actual appended index and sets `appenderror` on incomplete append. [WAL flush](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/replication/walreceiver.c#L1468-L1492), [adapter](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L225-L267), [physical check](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_log.c#L662-L680), [response](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/consensus/algorithm/paxos.cc#L1904-L1930).

This establishes an implementation mechanism for the byte/position link, replacing the earlier description of it only as an open obligation. It is still a **partial proof**: duplicate/cache/mock/log-only paths, role changes and failure recovery must preserve the same contract. The leader's `appendWithCheck` deliberately passes `check_lsn=false`; it relies on the earlier flushed-point producer. Numeric term/LSN/TLI checks alone do not prove history ancestry. The physical-check loop and adapter error policy require fault tests. [Checks](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/consensus_repl.c#L1517-L1593), [leader adapter](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/polar_dma/libconsensus/polar_wrapper/polar_consensus_log.cc#L270-L273).

Here the synchronous `XLogFlush` consensus wait precedes default terminal CTS/CSN status; CLOG marking is a conditional debug path. Early COMMITTING/CSN assignment before COMMIT WAL is not terminal commit. That is stronger than merely delaying the client reply, but not a proof about all asynchronous/checkpoint/recovery paths. [Commit ordering](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/src/backend/access/transam/xact.c#L1301-L1316).

## Source/license boundary

- `polardb/PolarDB-for-PostgreSQL`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/polardb/PolarDB-for-PostgreSQL/blob/92b47e57851bb29b58d3b5afb6c44751588122be/LICENSE).

## Expanded dossier: static review, 2026-12-22

RU/EN pairs follow the shared six-question framework and product principles. This is source analysis; no new builds/tests/experiments ran. Earlier artifacts/dates retain their scope.

**Public PolarDB X-Paxos/DMA joins physical PostgreSQL WAL to a separate consensus-position log and core waiting.** Unlike Dirac payload-ledger entries, an ordinary consensus entry identifies WAL LSN/TLI: ACK must certify the corresponding physical bytes. This studies the pinned PG11.2-based fork with X-Paxos v1.9.9.8, not closed Parallel-RAFT.

- [project-overview](project-overview.md)
- [analysis-brief](analysis-brief.md)
- [architecture-overview](architecture-overview.md)
- [architecture-analysis](architecture-analysis.md)
- [commit-barrier-analysis](commit-barrier-analysis.md)
- [source-verification](source-verification.md)
- [user-experience](user-experience.md)
- [admin-experience](admin-experience.md)
- [design-takeaways](design-takeaways.md)
