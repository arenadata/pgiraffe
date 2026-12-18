# Architectural dossier quality recheck

English | [Русский](architecture-recheck.ru.md)

2026-12-18. **Useful for comparing specific architecture mechanisms; not an exhaustive lifecycle analysis of each system.** The previous deep pass improved the corpus substantially, but its depth is uneven. Important remaining work includes available source paths, not only missing runtime tests.

## What was rechecked

All58 dossier pairs were assigned an explicit review:39 brief/deep pairs and19 source/availability boundaries. Reviewers crossed project-family ownership. They read the dossier arguments and compared selected positive and negative claims against pinned code; the coordinator reviewed shared summaries and critical new findings. This was not a second line-by-line audit of every source tree or every translation sentence. No new internet census, version upgrade, full product build or SQL failover campaign was performed. [Per-project assessment](architecture-recheck-matrix.md), [machine-readable evidence and changes](architecture-recheck.json).

A missing project feature is not automatically a weak dossier: a source-supported inactive-build boundary can be conclusive for that classification. Conversely, a long dossier or20 answered Q rows does not establish a complete mechanism.

## Direct answers to the three quality questions

| Question | Assessment | What still limits the result |
|---|---|---|
| How exhaustive are the dossiers? | Objects of consensus, process/build wiring and distinct stores are generally clear. Several normal/error/restart chains are concrete and reusable. | Full physical recovery, snapshot generation reconciliation, data membership/admission and concurrent failure paths are not uniformly closed. Several available implementations still need source tracing. |
| How clearly do they explain critical Raft features? | Stable-vote/log ACK, predecessor checks, current-term commit, inherited-prefix apply and adapter contracts have concrete source examples and counterexamples. Other protocols remain distinct. | Some generic protocol/Q tables described an adjacent mechanism or even a nonexistent log/snapshot. Those explicit inaccuracies were corrected. Library membership/compaction/error consumers remain partial in several dossiers. |
| How precisely is integration with native PG explained? | The strongest paths identify actual flush/SyncRep feedback, native prepared-transaction hooks, SQL effect/progress transactions, policy reload/readback and promote/fence actions. | A list of WAL/MVCC/checkpoint nouns is not an inspected integration path. Exact error/restart/cancellation and publication/admission callers, target PG version and unmodified-versus-patched scope still need improvement in the named cases. |

## Strong architecture mechanisms worth retaining

- **dirac:** independently writable term/payload history, current-term certification and staged ledger install, separated from in-place PGDATA restore and speculative-page repair.
- **ShardPG:** durable physical ingress/RDL evidence, native prepared verdicts and OPEN→END_SEEN→checkpoint/COMPLETE baseline recovery. Remaining transport/fork/concurrency limits must stay explicit.
- **Patroni, pg-ha and Multigres:** actual synchronous-policy transition machines, reload/catch-up or outgoing/Both/incoming rules and recovery of pending state. These are useful positive mechanisms, not only defect lists.
- **pg_broker:** constrained broker effect, membership, applied LogId and saved result in one native PG transaction; the missing distributed runtime is a separate boundary.
- **ClusterGuard:** actual control-read barrier and fence→verify→authorize→promote workflow, conditional on agent/time/data-evidence assumptions.

These are strengths of the described paths, not a ranking of product reliability. [Source-backed per-project review](architecture-recheck-matrix.md) records the remaining limits.

## Material corrections made

| Dossier | Correction | Why it matters |
|---|---|---|
| [Masahiko pg_raft](masahiko-sawada-pg-raft/architecture-analysis.md) | The two-column replacement mask is `{true,false}`: the updater changes current_term but retains the prior voted_for. The native heap_modify_tuple contract was independently checked. | Calling this “durable term/vote in PG tables” was too strong. A PG table only persists the fields actually replaced. No running-PG double-vote experiment is claimed. |
| [Neon](neon-safekeepers/architecture-analysis.md) | Safekeeper WAL send cap is not pageserver publication. | Evidence for one component cannot establish another component's apply/read boundary. |
| [Geryon](geryon/architecture-analysis.md) | JSON decode failure skips immediate cursor Store; FSM error logs then advances. | Distinct error branches must not be summarized as identical progress semantics. |
| [VALKV](valkv-pgcluster/architecture-analysis.md) | A process-state probe error becomes false and skips that watchdog iteration's stop/exit. | Stop failure is not the only failure branch of fencing. |
| [pgbattery](pgbattery/architecture-analysis.md) | Backend eviction is attempted; a failed termination is logged while read-only closure can still return Fenced. | A fence result is not proof all existing sessions were revoked. |
| [Hyperion and fork](hyperiondb/architecture-analysis.md) | Shipped rejoin/watchdog scripts were available and are now traced, including ignored inplace stop, poll exhaustion and unchecked final start. Deployment selection remains unknown. | “External helper” did not justify leaving available source unread. Marker and inplace branches have different outcomes. |
| [pg-agent](pg-agent-rs/architecture-analysis.md) | Ordinary atomic apply does not make two-write FSM/snapshot-metadata installation atomic. | Restart between those writes needs its own reconciliation argument. |
| [ShardPG](shardpg/architecture-analysis.md), [pgControlPlane](pg-control-plane/architecture-analysis.md), [pg_leader](pg-leader/architecture-analysis.md) and other Q tables | Removed stale untraced-baseline wording and phantom control-log/snapshot/index claims; narrowed term→timeline and term-map answers. | Structural completeness had concealed factual template errors. |

The [PySyncObj reproduction](patroni-raft/experiments/README.md) had a separate portability defect: its copied relative dependency path could import an unintended installed package. The harness now requires an explicit source root, verifies package hashes and was rerun on the exact0.3.8 artifact, with a wrong-source negative control. The original externally executed result remains valid; this does not become a process-kill, power-loss or Patroni-cluster test. Other previous test outcomes were reviewed rather than rerun.

## Work still needed before treating a dossier as a complete architecture reference

| Priority | Available source work still open | Separate executable evidence |
|---|---|---|
| Physical WAL systems | dirac buffer/checkpoint/prepared paths; ShardPG concurrent2PC and full transport/fork variants; Neon compute/pageserver, donor retention and membership; PolarDB special append/cache/learner paths | Rejected suffix after checkpoint, interrupted install, native promotion/publication and power-loss faults |
| HA/data quorum | Complete supported topology/ACK-holder admission, sync-set/member changes, actual stop/eviction consumers and startup lease/role reconciliation | Paused host, direct old sessions, failed stop, unavailable freshest holders |
| Multiple stores/FSM | Exact constructor and post-error recovery with FSM-new/progress-old or stale snapshot metadata; retained result and purge rules | Crash at each write/rename/COMMIT boundary, commit-unknown retry |
| Command/decision integrations | ProtectDB log truncation/restart independently of missing SQL ledger; Orochi prepared-outcome recovery; actual RAM final promotion target and runtime wiring | Once a connected path exists, SQL effect/progress and participant-restart faults |
| Clients and reads | Trace actual proxy/driver consumers, cache expiry, snapshot and serving gates; distinguish topology/control reads from SQL | Lost reply, partial response, in-flight transaction and fresh-read/dependent-write tests |

Closed engines and an unpinned deployed dependency are different evidence limits. Public helper or library source is not “unavailable” merely because it was not traced. Genuine missing implementations need an explicit scope boundary rather than a research TODO to invent the feature.

## Clarity and concision

The project-specific chains are the valuable part. Repeated generic PG paragraphs and mechanical Q1–Q20 answers add length while sometimes weakening precision. Explicit contradictions were fixed in this pass; wholesale literary rewriting was avoided to preserve technical evidence. Further editing should put the actual object/ACK/native integration/restart contract first, use “not applicable” for irrelevant questions, and retain longer text only for causal chains and necessary failure branches. RU/EN claim-bearing passages and corrections were compared; this was not a complete literary translation audit.

Read this quality assessment alongside the [integration problem catalogue](integration-problems.md) and [coverage](deep-coverage.md). The corpus supports design comparisons and targeted experiments today; it does not yet support unqualified claims that every critical lifecycle has been fully reconstructed.
