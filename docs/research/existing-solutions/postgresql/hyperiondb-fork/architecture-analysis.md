# armantarkhanian/pg-raft: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `270dcdbe8700f88c6fe090575a91e227b8ceb56d`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Fork-specific scope

This tree is pg_replica0.7.2, not HyperionDB0.7.7. Byte comparison confirms src/store.rs is identical at the two pinned SHAs, so the control persistence/apply/snapshot trace in the [Hyperion analysis](../hyperiondb/architecture-analysis.md) applies to that file. Runtime/supervisor/failover files differ and are not covered by that identity. [1](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L236-L370)

The fork creates OpenRaft with persistent control adapters and selects Decision{seq,primary}; native PG carries SQL WAL. Its supervisor also preserves sync waits on authority loss, fences before sync changes and unfences afterwards. However its lib.rs lacks the newer adopt_primary workflow, asynchronous post-repoint primary timeline-history probe and replay-position helper. Its watchdog uses spawn_watchdog and periodically respawns rather than the newer start_watchdog path. These are source deltas, not evidence that every newer mechanism is a correctness fix. [2](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600)[3](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L185-L280)

Crash after decision before supervisor SQL leaves durable control intent and physical role/config to reconcile. JSON snapshot cannot restore PGDATA, and chosen scalar LSN cannot prove ancestry. Existing read-write transactions/direct overrides are not revoked merely by setting default read-only. Rejoin is a configurable external helper; its shipped source is traced below, while the actual deployed path/environment remains unknown. No SQL request dedup or ReadIndex barrier is established.

Established: identical store contract and independent supervisor delta. Partial: full watchdog process lifetime, all fork safety differences, complete snapshot/restart windows and frozen-host fencing. No build or runtime tests. The shared store does not justify importing the newer supervisor's repair/adoption behavior into this fork.

## PostgreSQL and protocol boundaries

WAL insert/write/flush, buffer eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks and redo remain native PG in the traced paths; orchestration reconfigures synchronous settings and invokes promote/rewind/clone. No per-record Raft hook or custom resource manager was established. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Requirement → implementation | Evidence status |
|---|---|
| Figure 2 stable vote/log before response | Control adapter/library boundary above; not a PG data certificate |
| §5.4/§5.4.2 election and current-term commit | Control-log property only; physical-history admission is separate |
| §6 membership | Control voters, synchronous ACK participants and PG eligibility are distinct |
| §7 snapshot/install | Control snapshot does not contain PGDATA or repair speculative pages |
| §8 reads/retries | No general SQL ReadIndex, durable request/result dedup or transaction migration established |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | Separate durable control state plus PG WAL/data, as traced above |
| Q5 | Control command/rule boundary, not each native WAL record |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | Control snapshot progress/configuration; PG checkpoint separate |
| Q10 | Physical prefix relies on PG history/eligibility, not equal control index |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Physical clone/catch-up separate from control snapshot/admission |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | Control metadata barrier does not filter speculative SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`src/store.rs:236–370`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L236-L370)
2. [`src/lib.rs:532–600`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L532-L600)
3. [`src/lib.rs:185–280`](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/lib.rs#L185-L280)

## Shipped rejoin/watchdog helper trace

Both pinned trees ship helper source; the configured deployed path/environment remains unknown. `rejoin.sh` marker mode writes a temp+mv restart marker without fsync and execs immediate stop. Inplace mode ignores the immediate-stop exit status, saves configuration, polls primary recovery status up to120 attempts, then proceeds even if the poll never succeeded. Rewind success restores configuration; failure removes PGDATA and runs full basebackup; basebackup failure exits1. It appends standby conninfo and starts PG, but lacks `set -e`/an explicit final-start check, so the final successful log call can mask failed `pg_ctl start`. These are source-derived error schedules, not executed failures. A failed stop is therefore especially significant before any destructive fallback.

`watchdog.sh` is byte-identical across the pins. It takes flock, probes every0.5s, ignores standbys, and on stale wall-clock heartbeat attempts default read-only ON plus reload. SQL failures are not escalated to process kill or backend eviction. After20 failed PG probes it exits; reconnect time can make the elapsed duration exceed the script log's approximate10s. It cannot itself fence a paused whole host or revoke an existing read-write transaction. The only rejoin-script delta is that the newer Hyperion pin removes standby.signal/recovery.signal before rewind; this is a source difference, not a proved safety fix. Child-result/rejoining-state and restart admission still need a connected parent/helper/PG trace.

[rejoin.sh:17–72](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/scripts/rejoin.sh#L17-L72), [watchdog.sh:20–52](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/scripts/watchdog.sh#L20-L52).

The current snapshot object is in memory: `open` reloads the durable FSM but initializes `snapshot=None` and snapshot_idx=0. Persisted decision/applied/membership and a rebuildable snapshot are different from durable current-snapshot metadata; the complete library recovery/compaction composition remains partial. [store.rs:308–337](https://github.com/armantarkhanian/pg-raft/blob/270dcdbe8700f88c6fe090575a91e227b8ceb56d/src/store.rs#L308-L337).
