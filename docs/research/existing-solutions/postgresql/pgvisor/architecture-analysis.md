# dreamoutbox/pgvisor: deep architecture trace

English | [Русский](architecture-analysis.ru.md)

2026-12-18; pinned commit [`7e335d2629ff40e967c26350bab9c906e88c2ac5`](https://github.com/dreamoutbox/pgvisor/tree/7e335d2629ff40e967c26350bab9c906e88c2ac5). Source trace and explicitly named checks; conclusions are bounded below.

## Actual authority path versus available Raft components

The active sidecar starts `spawn_election_monitor`, not an OpenRaft runtime. Source-wide searches of executable construction, `Raft::new`, `client_write`, exports and consumers establish that OpenRaft 0.9.25 adapters and `FailoverOrchestrator` are separate unused components at this pin. The latter's unit-test lease is not the active monitor's authority. [actual startup](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/main.rs#L394-L400); [separate orchestrator](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/raft/orchestrator.rs#L77-L120)

```text
HTTP peer status -> local reachable-ID set -> five misses -> min-ID promote
local process supervisor -> native PG physical streaming/restore/reclone
proxy HTTP monitor -> routing topology + restore_epoch -> backend pool
available but unconnected: OpenRaft types / log store / FSM / orchestrator
```

This finding closes the architectural question for the inspected executable: its PostgreSQL authority is a custom polling/election mechanism, not Figure 2 Raft. It does not imply that every storage component is absent.

## State, replication and durability

| State | Active owner | Durability and meaning |
| --- | --- | --- |
| local role/config, heartbeat misses, reachable IDs | Sidecar locks and election loop | Process-local observations; no persisted exclusive vote or accepted-history comparison on this path. |
| PG history | Native primary/standby WAL and PGDATA | Ordinary physical replication and local recovery; no Raft commitIndex gates replay. |
| restore/rejoin generation | Control/restore workflow; proxy tracks restore_epoch | Pool invalidation identifies a restored generation, not a quorum durability certificate. |
| optional Raft log/vote/FSM | Available OpenRaft adapters | Not consulted by active election; FSM temp file is synced then renamed without directory fsync in that method. |

Optional adapter apply persists control metadata after changing memory; errors propagate as storage errors. Its snapshot contains control roles/nodes/KV/membership, not PG pages. These are potential adapter behaviors, not end-to-end live guarantees. [FSM persistence](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/state_machine.rs#L110-L133); [unused adapter apply](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-core/src/storage/engine.rs#L279-L308); [routing/restore epoch](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/main.rs#L286-L339)

## Election, promotion and fence chain

A standby polls peer `/control/status`, counts unique running/restoring node IDs, resets misses when a leader is seen; after five misses and a reachable-count threshold, the smallest ID promotes itself via supervisor and changes local role/config. No term/last-entry freshness or durable vote accompanies those observations. Asymmetric status views can therefore lead to different eligible minima; confirming TCP/HTTP reachability does not make those views exclusive. This is a source-derived schedule, not a reproduced split brain. [active election](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L169-L245)

An existing leader polls for another running leader and fences itself when detected. That is reactive overlap handling; it does not prove old-primary stop before a new node promotes when the partitions cannot observe each other. `fence()` first marks status fenced, then calls immediate pg_ctl stop, falling back to child.kill. Several wait/kill outcomes are discarded and the method returns Ok after clearing child_pid. Thus recorded fenced status is not by itself verified physical isolation under every stop failure. [competing-leader reaction](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L125-L160); [fencing](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L311-L367)

A fenced node finds an HTTP leader and invokes `resync_from_primary`: stop/clear/reclone through pg_basebackup, update conninfo and start physical standby. This is native physical state replacement, separate from Raft InstallSnapshot and learner membership. Crash/retry during destructive reclone and promotion needs a physical-state/workflow-generation proof. The code paths are present; no such failure campaign was executed. [auto-rejoin](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L55-L94); [physical reclone](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L993-L1076)

## Client outcome: a substantive unsafe inference

The proxy classifies simple SQL to choose Leader/Standby and forwards query bytes. On write_all error it acquires a new backend and retries the same bytes. On EOF/read error it retries whenever **zero response bytes reached the client**, including leader-routed writes. No request identity, effect lookup or idempotence test guards these retries. [query send/retry](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/session.rs#L253-L340); [lost-response retry](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-proxy/src/session.rs#L343-L403)

Reachable schedule: autocommit `INSERT` or `UPDATE balance=balance+1` commits on the old backend; its response is lost before the proxy forwards any bytes; the chosen new backend retains that commit; the same query executes again. Absence of a response is not evidence that the effect did not happen (§8). This path was independently source-checked by another reviewer; no network/PG duplicate-effect experiment was run. A partial write error is similarly an unknown server receipt, not guaranteed zero execution. Read/write splitting additionally does not provide a fresh-read barrier on standby.

## Crash windows and Raft/PGiraffe mapping

| Boundary | Consequence/required contract |
| --- | --- |
| Role/promotion versus status publication | PG may be promoted while local/control state publication fails; reconcile actual PG role, do not infer exclusive authority from role strings. |
| Fence flag versus confirmed process death | Failure to kill/stop can leave a writable process despite local fenced status. |
| SQL commit versus proxy response | Blind retry can duplicate an effect; preserve unknown outcome unless durable dedup exists. |
| Reclone versus restart | New PGDATA and conninfo must form an identifiable generation; a control snapshot alone cannot restore them. |
| Optional FSM file rename versus crash | File sync alone lacks directory publication durability, but this inactive adapter is not the active-election safety boundary. |

Figure 2 stable votes, matched-prefix quorum and current-term commit are **not implemented by the active election path**. §6 membership and §7 InstallSnapshot cannot be inferred from its OpenRaft dependency. §8 lost-response retry is directly relevant to the active proxy. **Q4/Q8–Q10:** available metadata adapters are not connected election history. **Q11/Q13/Q15:** native reclone is real; crash-safe composition remains separate. **Q16/Q17:** SQL/MVCC stay native; no data consensus replay/read gate. **Q18–Q20:** routing and pool-draining do not establish publication order, standby-lock progress or inherited-WAL certification. Q1–Q3/Q5–Q7 native-WAL representation is outside this actual implementation.

Evidence is a static build/call/normal/error/rejoin trace. No Rust build or PgVisor cluster was run: operational Raft wiring is demonstrably absent, while a live proxy retry reproduction would require a separately built instrumented integration test. The negative wiring result is not based merely on missing local Cargo.

## Independent recheck: loss of contact and destructive rejoin

The active leader branch checks only for another observable running leader; it does not self-fence simply because its reachable count fell below a majority. Therefore isolated-old-primary overlap cannot be ruled out by the standby election's reachable threshold. This is a source-level authority gap, not an executed two-primary test. [Leader branch](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/election.rs#L125-L160).

`resync_from_primary` marks Restoring, discards the result of `stop()`, then enters the physical clear/reclone path. After primary readiness succeeds, it removes old PGDATA children while discarding removal errors. Thus a confirmed stopped source is not an enforced precondition of destructive data-directory replacement in this path. A failed stop is more specific than the generic interrupted-install obligation above; no destructive test was run. [Stop/clear sequence](https://github.com/dreamoutbox/pgvisor/blob/7e335d2629ff40e967c26350bab9c906e88c2ac5/crates/pgvisor-sidecar/src/supervisor.rs#L993-L1064).


## Individual Q1–Q20 dispositions

The table states applicability to PGiraffe's native-WAL design; evidence and qualifications are in the traces above.

| Question | Mechanism / boundary |
| --- | --- |
| Q1 | Active polling election leaves native WAL headers unchanged; available Raft adapters are not the authority path. |
| Q2 | Active authority has no Raft log index/native LSN mapping; reachable IDs and misses drive promotion. |
| Q3 | Active election has no durable Raft term; PG timelines remain native. |
| Q4 | Active role/misses are process state; native PGDATA is durable. Optional Raft stores do not supply active durable votes. |
| Q5 | No active data-consensus entries; optional control adapters cannot establish native WAL entry boundaries. |
| Q6 | No current-term native WAL certification; active min-ID election/promotion is a separate protocol. |
| Q7 | No RM_RAFT_ID/native consensus WAL resource manager on the traced path. |
| Q8 | No native term-to-WAL-position map or rebuild procedure for such a map. |
| Q9 | Restore epoch invalidates pools, not a native checkpoint/consensus certificate; optional FSM snapshots are inactive. |
| Q10 | A control entry identity does not prove a PostgreSQL WAL prefix or timeline ancestry. |
| Q11 | Fenced node physically reclones via basebackup; stop/clear errors are not fully enforced, so safe destructive repair is not established. |
| Q12 | No measured bound on native speculative WAL/pages or checkpoint divergence cost. |
| Q13 | No measured rewind-versus-rebuild crossover; operational repair is distinct from control recovery. |
| Q14 | Native PG can persist speculative changes; no page-persistence exclusion mechanism is added. |
| Q15 | Physical reclone exists outside InstallSnapshot; interrupted generation/conninfo and verified stop need separate validation. |
| Q16 | Native COMMIT/MVCC remain separate; zero client bytes triggers retries even for writes, leaving duplicate-effect risk after lost reply. |
| Q17 | No SQL ReadIndex-to-MVCC snapshot/replay barrier is implemented by this control path. |
| Q18 | No SQL publication-gap/complete-prefix fresh-read mechanism is added. |
| Q19 | No protocol resolves a SQL ReadIndex wait blocked by its own standby lock. |
| Q20 | Reachability/min-ID and reactive overlap handling neither certify inherited WAL nor prove old-primary stop before new promotion. |
