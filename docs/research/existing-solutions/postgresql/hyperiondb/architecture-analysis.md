# hyperiondb/hyperiondb: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `e19a55a1a0aa52dbe52fcc5c6bf8438403403f77`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Persistent decision, separate physical history

pgrx background supervision uses OpenRaft0.9.25, JSON log/vote state and separate JSON FSM. Entries select `Decision{seq,primary}`; they do not carry SQL/WAL. Append persists before callback; vote and committed progress persist the log state. Atomic save checks file sync, rename and directory sync; corrupt existing JSON panics. FSM apply stores decision/applied/membership before notifying the supervisor. Snapshot contains that control FSM and membership only. [1](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154)[2](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L370)

OpenRaft's loosen-follower-log-revert feature changes detection of a follower whose previously matched log recedes: it logs a warning where the disabled-feature path uses a debug_assert (the latter is build-dependent). It does not reconstruct missing PG data or authorize a fresh incarnation to forget election state. Separate raft directory survives native rejoin if the script preserves it. Dynamic membership operations were not established beyond configured initialization. [3](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L20-L42)

The supervisor collects live gossip, requires live majority and selects scalar highest LSN, with role/ID ties. It also supports explicit adopt_primary requests from live non-recovery nodes. Decision authority uses recent peer contacts. The SQL action path fences before changing sync configuration and unfences afterwards; it deliberately retains names when authority is lost so blocked commits are not accidentally released. A decision and a successful ALTER SYSTEM are independent durable effects; restarted supervision observes the stored decision and PG role rather than replaying SQL entries. [4](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)

Data eligibility is not proved by scalar LSN across unrelated histories. The newer supervisor probes primary timeline history after repointing and invokes rejoin on divergence; that repair mechanism is separate from candidate ranking. Default read-only changes defaults for future transactions, not a generation check inside each existing COMMIT. An existing read-write transaction/direct privileged session and a frozen supervisor therefore need an operational fencing contract. Watchdog is configured externally; no freeze test was run. [4](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)[5](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L530-L713)

## Crash windows and evidence status

A crash after control decision but before PG action causes reconciliation; it does not mean promotion occurred. A crash after PG promotion but before sync/unfence can leave a private primary that must remain fenced. Log/FSM files are independent; normal ordered persistence and library replay are required after a crash between them. PG checkpoint/replay can materialize WAL without any decision-log SQL publication certificate. Conflict repair is script-driven, not Raft snapshot install.

Established in source: persistent control adapter, corruption policy, sync-preserving fencing order, adoption and timeline-rejoin delta. Partial: whole-host/existing-session fencing, complete control-log/FSM crash matrix, candidate ancestry and dynamic voter admission. No Cargo/pgrx build, script execution or PG integration test. Stock PG remains responsible for WAL/flush/SyncRep/ProcArray/MVCC; no SQL ReadIndex/durable SQL dedup bridge found in the traced modules.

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

1. [`src/store.rs:35–154`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L35-L154)
2. [`src/store.rs:236–370`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L236-L370)
3. [`Cargo.toml:20–42`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/Cargo.toml#L20-L42)
4. [`src/lib.rs:358–477`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L358-L477)
5. [`src/lib.rs:530–713`](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/lib.rs#L530-L713)

[OpenRaft0.9.25 follower-revert feature](https://github.com/databendlabs/openraft/blob/8815cdba2826f74e848acef361ad03f93bb1c3f8/openraft/src/replication/mod.rs#L563-L585).

## Shipped rejoin/watchdog helper trace

Both pinned trees ship helper source; the configured deployed path/environment remains unknown. `rejoin.sh` marker mode writes a temp+mv restart marker without fsync and execs immediate stop. Inplace mode ignores the immediate-stop exit status, saves configuration, polls primary recovery status up to120 attempts, then proceeds even if the poll never succeeded. Rewind success restores configuration; failure removes PGDATA and runs full basebackup; basebackup failure exits1. It appends standby conninfo and starts PG, but lacks `set -e`/an explicit final-start check, so the final successful log call can mask failed `pg_ctl start`. These are source-derived error schedules, not executed failures. A failed stop is therefore especially significant before any destructive fallback.

`watchdog.sh` is byte-identical across the pins. It takes flock, probes every0.5s, ignores standbys, and on stale wall-clock heartbeat attempts default read-only ON plus reload. SQL failures are not escalated to process kill or backend eviction. After20 failed PG probes it exits; reconnect time can make the elapsed duration exceed the script log's approximate10s. It cannot itself fence a paused whole host or revoke an existing read-write transaction. The only rejoin-script delta is that the newer Hyperion pin removes standby.signal/recovery.signal before rewind; this is a source difference, not a proved safety fix. Child-result/rejoining-state and restart admission still need a connected parent/helper/PG trace.

[rejoin.sh:17–73](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/scripts/rejoin.sh#L17-L73), [watchdog.sh:20–52](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/scripts/watchdog.sh#L20-L52).

The current snapshot object is in memory: `open` reloads the durable FSM but initializes `snapshot=None` and snapshot_idx=0. Persisted decision/applied/membership and a rebuildable snapshot are different from durable current-snapshot metadata; the complete library recovery/compaction composition remains partial. [store.rs:308–337](https://github.com/hyperiondb/hyperiondb/blob/e19a55a1a0aa52dbe52fcc5c6bf8438403403f77/src/store.rs#L308-L337).
