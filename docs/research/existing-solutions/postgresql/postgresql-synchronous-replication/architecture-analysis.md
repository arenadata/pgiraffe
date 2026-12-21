# PostgreSQL synchronous physical replication: architecture analysis

English | [Русский](architecture-analysis.ru.md)

Stock PostgreSQL 18.0 streams [WAL bytes](#6-log-unit-production-and-apply) from a primary to physical standbys. [Remote progress](#5-replication-and-wait-modes) can release its [backend wait](#1-wal-boundaries-commit-and-recovery). It has no Raft log or distributed commit barrier. An operator or manager handles [role changes](#4-live-changes-and-promotion); clients [reconnect](#2-client-operation-during-role-change), and new standbys start from [physical backups](#3-initial-state-and-catch-up).

## 1. WAL boundaries, commit and recovery

**Verified source.** WAL insert and local flush are distinct. A standby has separate write, flush and replay positions. On the [normal commit path](../../postgresql-synchronous-replication.md#3-when-can-a-wait-end), the primary flushes through the commit record, sets local commit status, and then waits with the transaction still active in the primary's process array. The wait affects normal reply timing and ordinary primary MVCC visibility. It does not hold back the physical stream, the standby's redo, or local page flushes.

The primary can leave the wait on query cancellation. The [cancellation branch](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L317-L325) issues a warning and executes:

```c
			SyncRepCancelWait();
			break;
```

Shutdown and clearing `synchronous_standby_names` have separate exit paths. These paths do not undo the local commit. The [prior checks](experiments.md#1-prior-executed-checks) observed standby publication before primary publication, local commit after cancellation, and local recovery of an unanswered commit. The 18.0 check also observed logical output during the pending wait.

**Documentation and inference.** Recovery follows valid WAL on the selected timeline. It does not truncate at a remote acknowledgement threshold. The [original recovery analysis](../../postgresql-synchronous-replication.md#5-four-architecture-questions) describes promotion replay and local crash recovery. A local suffix can survive restart, while a different promoted history can omit it. WAL truncation alone does not establish that the former primary's data files match that history. Keep it fenced until [rewind or rebuild](admin-experience.md#3-recover-and-rejoin).

**Sources:** [Original commit analysis](../../postgresql-synchronous-replication.md#3-when-can-a-wait-end), [original recovery analysis](../../postgresql-synchronous-replication.md#5-four-architecture-questions), pinned `syncrep.c` above, [prior executed checks](experiments.md#1-prior-executed-checks).

## 2. Client operation during role change

**Documentation.** An operator or manager establishes role authority. libpq can try several hosts at connection time and require `target_session_attrs=read-write`. This checks server behavior, not exclusive writer authority. It does not transfer a session. Existing connections to the old primary can fail; a connection already on the standby can survive its promotion.

An open transaction rolls back when its backend exits, but a transaction already committed does not roll back because the reply was lost. This also applies to an autocommit write. See [session recovery](user-experience.md#2-failure-and-session-state) and the [request ID contract](../../postgresql-synchronous-replication.md#client-retry-contract).

**Sources:** [Original client analysis](../../postgresql-synchronous-replication.md#5-four-architecture-questions), [libpq connection options](https://www.postgresql.org/docs/18/libpq-connect.html), [protocol termination](https://www.postgresql.org/docs/18/protocol-flow.html#PROTOCOL-FLOW-TERMINATION), [hot standby](https://www.postgresql.org/docs/18/hot-standby.html).

## 3. Initial state and catch-up

**Documentation and prior source analysis.** Copy a physical base backup from the primary or an eligible standby using `pg_basebackup -X stream -R`. The backup label identifies the checkpoint. Startup begins from its redo position and must meet consistency and backup-end conditions before it can serve standby reads. Keep WAL continuous across backup and startup: reuse the physical slot chosen for backup, or supply all required segments through retention or archive. The standby resumes from valid WAL and follows the selected timeline history. If the required segment is absent from every source, take a new backup.

**Limit.** Being able to serve a standby query, satisfying an acknowledgement at a given LSN, and being eligible for promotion are separate conditions. An external controller must decide the last one.

**Sources:** [Original backup trace and pinned code](../../postgresql-synchronous-replication.md#5-four-architecture-questions), [`pg_basebackup`](https://www.postgresql.org/docs/18/app-pgbasebackup.html), [standby operation](https://www.postgresql.org/docs/18/warm-standby.html).

## 4. Live changes and promotion

**Verified implementation, inherited evidence.** A reload can change `synchronous_standby_names` while servers run. `FIRST N` selects by priority and uses the oldest position among the selected standbys for each wait level. `ANY N` uses the Nth latest position at each level. An eligible sender is active, matches the list, is streaming or stopping, and has reported a valid flush position. Its progress must reach the requested LSN before it can satisfy that wait. With too few eligible standbys, the target count does not shrink automatically.

**Inference.** Adding a standby to the list gives it acknowledgement eligibility, never a vote. There is no configuration record that atomically changes voting rights, no joint transition and no rollback across nodes. A partial rollout can leave different local policies. An operator can remove an unavailable standby or lower the threshold without its participation. This changes what future replies prove. Clearing the list can also release current waiters. Removing the primary requires external fencing, history selection, promotion and routing.

With `ANY 1 (b,c)`, A and B can flush X and A can acknowledge X while C still lacks it. If A fails, promoting C without first recovering X can lose an acknowledged write. This is a failure schedule, not an observed failover. Compare LSNs only after checking timeline ancestry.

**Sources:** [Original membership qualifications](../../postgresql-synchronous-replication.md#5-four-architecture-questions), [fixed failure schedule](../../consensus-comparison.md#2-postgresql-baseline), [candidate count and selection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L603-L649).

## 5. Replication and wait modes

**Documentation.** The same native physical stream runs regardless of whether a transaction waits for a remote copy. These settings describe ordinary logged write commits with `fsync=on`.

| `synchronous_commit` | Normal local wait | Remote wait with a configured synchronous set |
| --- | --- | --- |
| `off` | No commit-time flush required | None |
| `local` | Flush | None |
| `remote_write` | Flush | Write to standby operating system; no standby disk flush required |
| `on` | Flush | Standby durable WAL flush |
| `remote_apply` | Flush | Standby durable WAL flush and redo |

With `synchronous_standby_names` empty, the remote waits are disabled. `on` then waits only for local flush. A nonempty list without enough eligible responders is a different case: the configured wait remains. `remote_apply` covers the participating standbys and does not advance earlier snapshots or grant read authority to every standby.

**Verified source.** The receiver [synchronizes the WAL file before advancing its flush position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L984-L1008). Its [status reply](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L1129-L1138) carries all three positions. The sender [stores the three values and calls SyncRep](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L2470-L2492) if it is not a cascading sender. Cascading replication can relay WAL but the downstream standby does not count towards the upstream primary's synchronous set.

Logical replication is a separate PostgreSQL facility. It is not part of this physical topology. The logical output in the [prior check](experiments.md#1-prior-executed-checks) probes publication; it is not the physical transport.

**Sources:** [WAL configuration](https://www.postgresql.org/docs/18/runtime-config-wal.html), [standby documentation](https://www.postgresql.org/docs/18/warm-standby.html), pinned `walreceiver.c` and `walsender.c` above.

## 6. Log unit, production and apply

**Verified source.** PostgreSQL's WAL insertion path [adds an assembled record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xloginsert.c#L523-L524). A [record header](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogrecord.h#L24-L51) has total length, transaction ID, previous-record pointer and resource-manager ID. Block references and resource-manager data follow as applicable. One SQL transaction can generate several WAL records, including a distinct commit record.

On the wire, a [`w` message contains a slice](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L3292-L3336) with start LSN, sender WAL end, send time and WAL bytes. A size-limited slice ends at a WAL page boundary and can split a record. The [receiver writes each payload at its start LSN](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L829-L851). The standby startup process [calls the record's redo function and then advances replay progress](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1993-L2021):

```c
	/* Now apply the WAL record itself */
	GetRmgr(record->xl_rmid).rm_redo(xlogreader);
```

The message is a transport unit, the WAL record is a redo unit, and the LSN locates bytes. There is no consensus entry or separate consensus state machine for either data or control.

**Sources:** Pinned `xloginsert.c`, `xlogrecord.h`, `walsender.c`, `walreceiver.c` and `xlogrecovery.c` above; [physical streaming protocol](https://www.postgresql.org/docs/18/protocol-replication.html).
