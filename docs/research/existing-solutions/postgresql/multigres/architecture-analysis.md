# multigres/multigres: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `9d4119805b83ca98ad7128441293a1366c312ce9`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Custom protocol, not vanilla Raft

Multiorch recruits participants and chooses rules; multipooler stores durable promises outside PGDATA and rule proposals/decisions inside PG. Rule number is coordinator term plus leader subterm; it is not a Raft WAL-record index. Replicated SQL/WAL remains PG-native. Do not apply Figure 2 mechanically to this own protocol. [1](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/rule_transition.go#L21-L98)

`UpdateRule` serializes under its action lock and drains prior rule writes before changing GUC policy. `BuildPolicyTransition` supports matching policy families, nested cohort changes at fixed N, or changing N on the same cohort. Both uses the smaller cohort or larger N so its ACK satisfies both rules. It rejects simultaneous cohort+N changes and nonnested replacements. This is a concrete restriction, not a fully general joint consensus membership API. `skipOutgoingQuorum` is an explicit alternate contract requiring safety established by the caller. [2](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/durability.go#L208-L255)[3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)

The path installs Both before SQL; promotion installs it while still in recovery, then runs the promotion hook. A single proposal transaction records undecided current_rule/history. Its synchronous PG commit is quorum evidence; then a separate CAS transaction marks exactly that proposal decided and flips history. Only afterwards is Incoming installed. A timeout may leave a locally committed undecided proposal; `maybeFinalizeStuckProposal` preserves its exact leader/cohort/policy and requires fresh synchronous confirmation before deciding. `confirmProposalQuorum` writes a no-op transaction under the policy rather than trusting observation alone. The code intentionally retains Both through decision, potentially waiting for outgoing members longer. [3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)[4](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L1437-L1525)

`SetPolicy` requires action lock and drained writes, sets synchronous_commit/names and reloads, caching only successful calls; cache correctness assumes it is the sole GUC writer. Clear checks recovery and refuses to clear on a primary. This prevents a demotion helper from releasing blocked primary commits by accidentally clearing names. SQL session overrides/direct clients are separate from gateway serving. PRIMARY/SERVING is published only after rule update succeeds, although promotion may already have happened privately. [5](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/sync_standby_manager.go#L230-L320)[6](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678)

## Durable states and crash windows

| State | Durable boundary / recovery |
|---|---|
| Revocation and recruit LSN floor | one promise file; temp write→file Sync→rename→directory Sync; publish memory only after save |
| Current proposal/decision and rule_history | PG transactions/WAL; proposal and decision are separate commits; restart observes unfinished proposal |
| Effective GUC vs auto.conf | separate writes/reload; reconcile against rule observation; cache assumes sole writer |
| PGDATA/physical history | rewind/basebackup and WAL replay; promise file remains outside data repair |

A directory-sync error returns failure despite new file possibly being visible. A crash between proposal ACK and decision must retain/discover the proposal, not replace it with an unrelated rule. A crash after decision but before Incoming leaves the stricter Both policy and is reconciled. These are control/data reconciliation mechanisms; they do not prevent arbitrary SQL local MVCC/replay from preceding a globally certified prefix. Lost SQL COMMIT reply still has unknown outcome; no general durable SQL request dedup was established. [3](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)[7](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L24-L105)

Source trace establishes these normal/error/retry paths. Full recruitment/data-holder proof, direct-client fencing under whole-host pauses and full bootstrap remain partial. Isolated policy unit tests are recorded in the external checkpoint; no distributed PG failover or power-loss test was run.

## PostgreSQL and protocol boundaries

The traced rule-store path uses native PG SQL/WAL transactions and reconfigures synchronous settings; promotion and optional pg_rewind appear in the traced multipooler flow. These traces do not audit every buffer/checkpoint/recovery or bootstrap implementation. No separate per-record Raft hook is implied by the custom rule protocol. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Own protocol obligation → actual mechanism | Evidence status |
|---|---|
| Durable authority promises | Revocation and recruit LSN floor atomically saved outside PGDATA before memory publication; not a Raft vote/log adapter |
| Safe supported rule changes | Both policy satisfies outgoing/incoming constraints before proposal; Incoming after decision; unsupported changes rejected |
| Proposal/decision recovery | Separate PG transactions and CAS; discovered undecided proposal retains exact contents and requires sync confirmation |
| Promotion and serving | Policy installed before promotion; PRIMARY/SERVING after rule update; direct-client fencing remains separate |
| Data bootstrap and promises | PG rewind/basebackup distinct from external promise continuity; no Raft InstallSnapshot inferred |
| Reads/retries (analogous to §8) | Metadata/rule authority is not a general SQL fresh-snapshot barrier or durable request/result dedup |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Coordinator term/leader subterm rule number is separate from PG timeline |
| Q4 | Separate durable control state plus PG WAL/data, as traced above |
| Q5 | Control command/rule boundary, not each native WAL record |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | Promise file plus PG rule/history transactions; no consensus snapshot recovery path established |
| Q10 | Physical prefix relies on PG history/eligibility, not equal control index |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Physical clone/rewind must preserve external promises; not a Raft snapshot install |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | Rule authority and sync-confirmed writes do not by themselves refresh existing SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | Rule proposal/decision writes certify a WAL prefix under the selected policy; this is its own protocol, not a native Raft term-start record |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`go/common/consensus/rule_transition.go:21–98`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/rule_transition.go#L21-L98)
2. [`go/common/consensus/durability.go:208–255`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/durability.go#L208-L255)
3. [`go/services/multipooler/internal/manager/consensus/rule_store.go:900–1080`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L900-L1080)
4. [`go/services/multipooler/internal/manager/consensus/rule_store.go:1437–1525`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L1437-L1525)
5. [`go/services/multipooler/internal/manager/consensus/sync_standby_manager.go:230–320`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/sync_standby_manager.go#L230-L320)
6. [`go/services/multipooler/internal/manager/rpc_consensus.go:628–678`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678)
7. [`go/tools/fileutil/atomic.go:24–105`](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L24-L105)
