# multigres/multigres


[Deep architecture analysis](architecture-analysis.md): transitions, durability, restart and evidence limits.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`9d4119805b83ca98ad7128441293a1366c312ce9`](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/multigres--multigres`. No upstream files changed.

**Update 2026-12-18:** Traced the custom Both→proposal→decision→Incoming policy machine, exact pending-proposal recovery, durable external promises and serving gate. Unsupported policy/cohort changes are rejected. Go1.26.2 targeted policy/transition tests passed; no distributed PG failover test. This is its own protocol, not a Figure2 Raft log.

## Custom WAL-backed authority/rule protocol, not Figure 2 Raft
Multiorch coordinator recruits poolers to revoke an outgoing rule, computes an eligible leader and runs a rule change. Poolers persist term-revocation promises outside the database; PostgreSQL stores current decision/proposal rows and physically replicates them. This is **native PG WAL + durable promises + quorum rule metadata**, not a Raft log of every SQL statement. [Failover coordinator](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multiorch/consensus/coordinator.go#L99-L156), [promise persistence](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/promise_storage.go#L30-L71).

Atomic promise publication fsyncs temporary file, renames and syncs its directory. Rule state distinguishes decision and outstanding proposal, and a stuck proposal is finalized under the appropriate outgoing/incoming durability policy before a new change. [Atomic write](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L87-L123), [rule representation](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/compare.go#L119-L132), [propagation](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L701-L765). This resembles consensus view/rule transition machinery; it must be evaluated under its own protocol rather than declaring Raft correctness from similar vocabulary.

Promotion records desired authority optimistically, then `DoUpdateRule` must succeed before publishing PRIMARY/SERVING to gateway traffic. Its durable gate is a PG rule write with synchronous standby acknowledgement. [Serving gate](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678). A control promise file and PG rule transaction therefore have independent crash/replay timelines. They need a recovery proof across both; no blanket SQL quorum-before-local-visibility follows. Cohort/durability-policy transitions are not a physical PGDATA snapshot install. Rewind readiness and routing generation are explicit metadata, not client-request deduplication.

## Source/license boundary

- `multigres/multigres`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/LICENSE).
