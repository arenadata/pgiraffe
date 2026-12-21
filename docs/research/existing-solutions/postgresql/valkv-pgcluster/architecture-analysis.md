# VALKV-LABS/pgcluster: deep architecture trace

English | [Русский](architecture-analysis.ru.md)

2026-12-18; pinned commit [`6941cb7045f6b723d7f8a2e9a4d80bb5df13c798`](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Source trace and explicitly named checks; conclusions are bounded below.

## Runtime, histories and state contract

The real runtime creates SledLogStorage and an empty TopologyStateMachine, wraps them in OpenRaft's storage adaptor and passes them to `Raft::new`. `raft/node.rs` placeholders are not the chosen executable path. The log carries topology/mode/primary/backup commands, not SQL or physical WAL. Agents perform PG SQL/lifecycle work after controller decisions. [runtime construction](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/mod.rs#L100-L160)

```text
control commands -> OpenRaft + sled log/vote -> in-memory topology FSM/watch
health/live PG positions -> candidate -> agent pg_promote -> SetPrimary
SQL -> PG native WAL/physical streaming/SyncRep independently
```

| State | Durable boundary | Restart consequence |
| --- | --- | --- |
| Vote and consensus entries | sled insert/batch then tree.flush; errors propagate | Durable protocol state, subject to complete storage error and suffix contracts. |
| Topology, membership, last applied | Process-local locks; apply returns after memory mutation/watch notification | Startup constructs an empty FSM. |
| Built/installed snapshot | JSON bytes/metadata in memory | No durable installed generation is written by these methods. |
| PGDATA/history | Agent-managed native PG | Not restored by topology snapshot. |
| Contact/safe mode | Agent-local monotonic tracker | Starts non-safe; lost contact eventually changes local admission. |

[vote/log persistence](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs#L157-L189); [apply/snapshot](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L104-L175); [install/current snapshot](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L177-L223); [safe-mode timer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/heartbeat.rs#L20-L90). Important distinction: a volatile FSM is permissible only if a trusted retained log or durable snapshot can reconstruct it. After consensus log purge, the reviewed build/install/current-snapshot methods provide no durable compacted image. A whole-controller restart after purge therefore needs recovery evidence absent from this path. This is a source-derived restart schedule, not an executed cluster loss.

## Normal and partial-failure paths

Candidate selection does fresh agent probes with timeouts rather than trusting stale controller positions. SyncStrict requires every configured nonexternal standby to answer before ranking LSN/priority. For the stated ANY1 two-standby example this locates the possible last ACK holder, trading availability for evidence. It does not become Raft RequestVote on PG WAL, and scalar positions still require a common history. [live data eligibility](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/candidate.rs#L13-L108)

`trigger_failover` calls Promote and verifies the target left recovery **before** proposing SetPrimary. The temporary published timeline is hardcoded1. A failed SetPrimary is logged; code continues with event recording and repointing. Thus actual PG role and committed topology can diverge. Retrying cannot safely assume failed metadata publication means promotion never happened. No stop-confirmation of the old PG is present in this function; overall safety depends on independent agent fencing, mode and data eligibility. [promote/publication](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/mod.rs#L73-L141)

Replica data is populated/repointed through separate agent seed/slots/native replication actions; none of those is control InstallSnapshot. Old failed primary is excluded from immediate repointing. PG membership and Raft voters remain different sets. The normal primary COMMIT/MVCC rule is native and settings-dependent, not tied to topology applied index.

## Authority and the actual agent watchdog

The quorum lease probes current control voters and counts successful connectivity, renewing from round start. A controller must additionally be current leader and hold that lease before NodeMonitor sends agent heartbeats. Thus the active producer is stricter than “any reachable controller sends heartbeats”. But successful network probes are not exclusive votes or a WAL certificate; the source needs the separate Raft-leader check. [quorum lease](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/lease.rs#L78-L121); [actual heartbeat producer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/node_monitor/mod.rs#L186-L209)

Agent heartbeat simply touches its contact tracker. It starts with safe mode false; after timeout the watchdog marks safe mode and records entry time. Promote rejects safe mode. A separate task, after an additional fence timeout, tests whether PG runs, requests immediate stop and exits; on stop failure it logs then exits. If is_running returns an error, unwrap_or(false) instead skips stop/exit for that iteration and the task keeps polling; observation errors can therefore defer fencing. Defaults are 10s contact timeout plus 30s additional fence delay; detached agents skip this safety path and fence timeout0 disables it. That is a timing/enforcement contract, not instant remote revocation. A frozen agent/host can delay the task. [heartbeat receiver](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/server.rs#L500-L511); [safe-mode timer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/heartbeat.rs#L20-L90); [hard-fence task](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/main.rs#L100-L143); [promotion action](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/server.rs#L140-L166); [default timeouts](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/config.rs#L102-L117)

There is no matching expiry hold-down in the shown promote-before-publication sequence. Whether a competing new primary can safely open sooner depends on full cluster modes/eligibility and other access controls. In SyncStrict, waiting for every standby may block that scenario; do not claim a split brain under all configurations from the timer mismatch alone.

## Raft properties and failure schedules

| Mechanism | Evidence/status |
| --- | --- |
| Figure 2 stable vote/log | Actual sled flush adapter present; dependency core rules not independently re-proved. |
| Matching/current-term commit | OpenRaft owns protocol; native PG LSN is candidate policy, not Raft log match. |
| Ordered control apply | Iterates entries and updates last_log; notification follows normal command application; effects are topology changes, not completed PG actions. |
| §7 snapshot/restart | Memory snapshot install cannot by itself reconstruct purged topology after process restart. |
| §6 membership | Library membership updates reach in-memory membership; PG seed/catch-up is independent. Complete operator transition/crash campaign not executed. |
| §8 reads/clients | Control watches/routing do not certify SQL snapshots or deduplicate SQL transaction retries. |

Discriminating schedules: purge then restart controllers; promotion succeeds but SetPrimary fails; old agent pauses longer than contact/fence deadlines; detached/off-fence node returns; a high numeric LSN from a divergent history answers eligibility. Preconditions and deployment modes must be retained in each test. No VALKV Rust build, agents, PG cluster or runtime fault tests ran in this pass; the conclusions above come from connected source paths, not unavailable-toolchain inference.

**Q4/Q9:** separate durable control log, incomplete durable compacted FSM. **Q10:** control LogId does not prove a PG prefix. **Q11/Q13/Q15:** seed/repoint/rebuild belongs to PG lifecycle, not metadata snapshot. **Q16/Q17:** native MVCC/replay untouched; no SQL commit/read gate. **Q20:** actual promotion/metadata ordering leaves an explicit reconciliation obligation. Q1–Q3/Q5–Q8 native-WAL encoding and Q18/Q19 publication/lock protocols are not supplied.


## Individual Q1–Q20 dispositions

The table states applicability to PGiraffe's native-WAL design; evidence and qualifications are in the traces above.

| Question | Mechanism / boundary |
| --- | --- |
| Q1 | No consensus changes to native WAL headers; the agreed object is control metadata. |
| Q2 | Control log indexes are separate from native record-end LSN; no shared position mapping. |
| Q3 | Control election terms are not PostgreSQL timelines; no unified branch identity follows. |
| Q4 | Sled vote/log flush is durable; topology FSM/applied/membership and snapshots are in memory. |
| Q5 | Control-command entry boundaries, not one native WAL record per entry. |
| Q6 | No native term-start WAL record. Control leader authority must be assessed separately. |
| Q7 | No RM_RAFT_ID/native consensus WAL resource manager on the traced path. |
| Q8 | No native term-to-WAL-position map or rebuild procedure for such a map. |
| Q9 | After log purge, no durable compacted FSM generation is written in traced build/install paths; no native checkpoint certificate. |
| Q10 | A control entry identity does not prove a PostgreSQL WAL prefix or timeline ancestry. |
| Q11 | Agent seed/repoint/rebuild repairs PG separately; watchdog stop is delayed and configurable, not confirmed remote fencing at promote. |
| Q12 | No measured bound on native speculative WAL/pages or checkpoint divergence cost. |
| Q13 | No measured rewind-versus-rebuild crossover; operational repair is distinct from control recovery. |
| Q14 | Native PG can persist speculative changes; no page-persistence exclusion mechanism is added. |
| Q15 | Agent-native seed/streaming is distinct from control snapshot; learner/control recovery does not install PGDATA. |
| Q16 | Native SyncRep/MVCC remain settings-dependent; SyncStrict probes all configured nonexternal standbys for data eligibility, not SQL apply. |
| Q17 | No SQL ReadIndex-to-MVCC snapshot/replay barrier is implemented by this control path. |
| Q18 | No SQL publication-gap/complete-prefix fresh-read mechanism is added. |
| Q19 | No protocol resolves a SQL ReadIndex wait blocked by its own standby lock. |
| Q20 | Promote precedes SetPrimary; failed metadata proposal does not undo PG promotion. Fresh LSN probes need common-history and sync assumptions. |
