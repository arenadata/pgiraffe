# Commit replication: Q17 challenge

**Verdict: Keep the bounded list as a candidate for retained heap versions. Do not approve unrestricted follower reads or automatic promotion yet.**
The list can hide later transaction decisions. It cannot restore files, transfer snapshot protection or establish authority.

```mermaid
flowchart LR
    A["Durable matching quorum"] --> B["Complete leader publication"]
    B --> C["Send publication notice"]
    C --> D["Follower can retire exclusions or apply an oversized tree"]
    D --> E["Optional remote apply acknowledgement"]
    E -. "cycle if required before publication" .-> B
```

The [old findings](#1-disposition-of-cr1cr8) need two important qualifications. Safe private work can precede commitment.
Requiring leader publication first prevents the original fresh follower-first miss. [The new cases](#2-new-challenges-and-controls) test what remains.

This review compares the [original eight findings](commit-replication-review.md#4-issue-register) with [Q17](../architecture/read-index-mvcc.md#8-in-memory-speculative-transaction-list).
The [source and cluster checks](#3-postgresql-180-checks) test PostgreSQL behavior. The [bounded checks](#4-bounded-order-and-membership-checks) test specific assumptions.
Neither establishes correctness of a PostgreSQL Raft implementation.

## 1. Disposition of CR1–CR8

The prior review assumed ordinary committed-only redo. [Q16](../architecture/speculative-replay.md) forbids follower SQL.
[Q17](../architecture/read-index-mvcc.md#7-build-the-snapshot-once) allows a protected follower view only after leader publication through the requested prefix.
“Addressed by rule” means the stated rule excludes the schedule, not that code or a formal model enforces it.

| Original finding | Disposition for Q17 | Recheck and acceptance condition |
| --- | --- | --- |
| [CR1: proof before redo](commit-replication-review.md#cr1-blocker-a-follower-needs-proof-before-redo) | Narrow the blanket rule. | Pause after XID expiration but before completed replay advances. No new snapshot can cross this interval. Private approved redo can proceed; protect every exposed effect and block unknown operations on every input path. Five voters with only A and B durable test actual rejection. A and B in three voters test missing knowledge. |
| [CR2: publication gaps](commit-replication-review.md#cr2-blocker-for-fresh-reads-a-later-publication-can-hide-an-earlier-gap) | Original fresh B-first miss excluded by rule. Leader tracking remains open. | If X is within S, A already published it. Otherwise B must hide it. This excludes the original same-leader dependent-write miss. Test delayed earlier decisions, a later leader, imported snapshots and write-target selection. An open X with no decision must not stall Y. |
| [CR3: wait completion](commit-replication-review.md#cr3-blocker-a-synchronous-wake-up-is-not-a-commit-certificate) | Confirmed leader blocker. | Reload released the stock wait. Require independent commitment for publication and success across cancellation, disconnect, asynchronous settings, termination, restart and protocol `Sync`. A lost reply after quorum is not an abort. |
| [CR4: inherited suffix](commit-replication-review.md#cr4-blocker-for-failover-how-does-b-certify-an-inherited-suffix) | Conditional progress blocker. | Lose A's notice after acknowledged X on A and B. B wins with C but cannot certify X by counting old-term copies. Private replay can remove one dependency only if every required operation is safe. Test blocked redo, no archive or new writes and repeated elections at one end. |
| [CR5: prepared outcomes](commit-replication-review.md#cr5-blocker-for-two-phase-commit-an-unconfirmed-abort-can-remove-a-prepare) | Confirmed if two-phase commit is supported. | The ring cannot restore a coordinator's rights. Protect prepare and both final outcomes. Test listing, locks and actual resolution separately. The local restart check does not prove loss after trusted repair. |
| [CR6: other interfaces](commit-replication-review.md#cr6-conditional-other-sql-interfaces-can-disclose-local-state) | Split by interface. | Block uncertified final logical output, consumption and authoritative outcomes. Define diagnostics, raw metadata and nontransactional sequences separately. Peeking is not slot advancement. A heap-only gate cannot establish these guarantees. |
| [CR7: voter sets](commit-replication-review.md#cr7-blocker-during-membership-changes-count-the-correct-voters) | Confirmed for reconfiguration. | The original joint-majority correction stands. Apply the chosen activation rule to election, commitment, certification and fresh read rounds. Do not combine replies from different rounds. No fixed-membership defect follows. |
| [CR8: rejected files](commit-replication-review.md#cr8-blocker-before-reuse-replay-limits-cannot-remove-rejected-physical-state) | Confirmed; scope expands to speculative followers. | A correct WAL limit cannot remove persisted bytes. Fence contaminated copies before restart, donation or promotion. Verify physical generation, prepared state, durable election inputs and fresh peer evidence after interrupted repair. |

**Sources:** Original source traces linked per row, [PostgreSQL checks](#3-postgresql-180-checks), [order checks](#4-bounded-order-and-membership-checks), [Raft §§5.4–6](https://raft.github.io/raft.pdf#page=8).

## 2. New challenges and controls

These are conditional schedules and design requirements, not failures observed on a Raft cluster.
Use `C` for known matching commitment, `P` for completed replay, `F` for the oldest supported new snapshot and `S` for the requested view.

### Q17-A. An oversized tree can block both ends

**Follow-up:** [The capacity policy](../decisions/speculative-list-capacity.md) selects rejection of follower reads in v1.
The original schedule below tests the earlier rule that required continuous readable coverage.

Assume X exceeds the entire ring, B must acknowledge application, and A retains the [pre-publication wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557).
A sends commitment through X. B cannot reserve X. Under [the capacity rule](../architecture/read-index-mvcc.md#83-capacity-and-restart), bypass requires retiring through X when replay completes.
Retirement needs A's publication. A waits for B. Emptying the ring does not help.

**Proposed exit:** Send commitment independently, complete local publication, notify B, then wait for any required remote application before client success.
B may receive the notice before P catches up. Advance F only with protected local completion. Retry lost notices even without new writes.
Test exact fit, one child over capacity, a full but drainable ring and a publication delay. Changing the wait order needs a PostgreSQL compatibility review.

### Q17-B. A reader can wait for itself

This case uses DDL **already committed before the next statement's request**. It does not require waiting for an open leader transaction.
An overlapping write outside the [fixed read target](../architecture/read-index-mvcc.md#7-build-the-snapshot-once) can be omitted.

The [lock experiment](#a-reader-can-block-the-replay-it-needs) establishes the first half.
If the same Read Committed transaction next waits for `ReadIndex` through the DDL, replay needs the reader's lock.
A latch-only barrier may escape ordinary detection: the backend [ignores the startup deadlock signal when no lock is awaited](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/tcop/postgres.c#L3105-L3111).
Require an interruptible, bounded conflict policy that releases the blocking lock. Test [finite standby conflict cancellation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/standby.c#L653-L678).
A retry that retains the lock is insufficient. Do not move an existing transaction to a different server.

### Q17-C. Protect the oldest admissible view, even between readers

Let `F=100`. Delay an authorized request at `S=100`. Advance C to 140 and apply destructive cleanup at 130 with no active reader.
The list may still cover 100 while the files do not. Checking only records beyond C fails even with committed-only replay.
Protect all admissible cuts and older pins, or atomically close affected admissions and retry delayed requests.
Never silently increase S. Keep F separate from leader authority. A notice from the old leader cannot prove the new leader has published X.

At capture, race XID expiration, completed P and ring wrap. Register the protection before making the capture available.
PostgreSQL [can install the backend horizon before releasing `ProcArrayLock`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2397-L2416).
Changing only a returned snapshot's `xmin` is insufficient. A retry counter cannot protect storage already reused during copying.
Test delayed replies repeatedly overtaken by F. Bound retries to avoid starvation.

### Q17-D. Snapshot transfer needs its own contract

Normal recovery [copies `subxip` even on overflow](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L638-L652).
Text export [can emit only `sof:1` for the subtransaction array](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1225-L1240).
The [import parser then sets `subxcnt=0`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1494-L1516).
An imported protected view cannot rely on that representation to preserve hidden top-level XIDs.
This matters for in-range XIDs. [Range checks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L1880-L1885) still hide XIDs at or beyond `xmax`.
Include [synchronized standby dumps](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/ref/pg_dump.sgml#L412-L422) in compatibility tests.
Reject unsupported transfer or prove that S, history, exclusions, parent mappings and physical pins survive independently of the exporter.
Test overflow and no overflow, exporter exit, parallel workers and retirement during transfer. An imported view is not a new fresh read.

### Q17-E. Outcome queries can contradict a protected scan

With five voters, only A and B hold X. B replays it privately. Its authorized heap view ends before X.
[`pg_xact_status()` checks live progress and local status](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/adt/xid8funcs.c#L654-L666), not private exclusions.
If this path remains open after local expiration, it can report a final commit that C, D and E can discard.
[Applications can use this API after losing a commit connection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/func.sgml#L27598-L27614).
Require verified history and outcome or refuse an ambiguous request. An old snapshot can legitimately differ from a later **certified** outcome.
The [observed helper mismatch](#a-standby-sql-snapshot-is-not-a-heap-visibility-oracle) is separate. Neither confirms a rejected transaction on stock PostgreSQL.

### Q17-F. Promotion needs a first publisher

**Strengthen the CR4 test.** Losing a notice need not lose all evidence. In fixed ABC, B might retain proof of A's original durable append and its own.
Those two can prove the original majority if the term, membership, persistence and history all match. Receipt of bytes alone is insufficient.

Use five voters instead. A, B and E durably store current-term X. Only A collects the replies and acknowledges X.
A and E fail before sharing their combined evidence. B wins with C and D, who lack X.
Compare a run where E never received X and A never acknowledged X. The survivors have the same evidence.
B must preserve acknowledged X in the first run, but cannot infer original commitment in both.
Counting new replicas of old-term X alone is insufficient. New current-term commitment can cover X in both runs.

Choose X outside the permitted speculative set. PostgreSQL [obtains the end after finishing recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5884-L5899)
and [initializes the new timeline at that end](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5987-L5999).
If certification requires a marker only available after that fork, the [original cycle](commit-replication-review.md#cr4-blocker-for-failover-how-does-b-certify-an-inherited-suffix) remains.
Test a durable ordered pre-fork entry bound to the exact tip. Preserve it in elections and compaction. This is a proposal, not a selected protocol.

Even if CR4 certification succeeds, an elected B can still need to replay an oversized X.
If it remains in readable-follower mode, B may wait for a publication notice that only B can issue after replay.
**Proposed exit:** Suspend follower admission, invalidate pending responses, drain or cancel pins and verify the installation.
Replay the certified selected history privately. Complete recovery and local publication before announcing readiness under current authority.
This does not certify the inherited suffix. Test crashes on both sides of each transition.

### Q17-G. Rebuild must preserve election evidence

Assume A and B durably stored acknowledged X. A fails before sending its commit notice.
Installing an older base on B and keeping only identity, term and vote can erase the sole surviving X.
B and C could then elect a shorter history. That would be an invalid installation, not a legal Raft rollback.
Preserve the required durable suffix and matching metadata independently of the base. Withhold votes and acknowledgements if continuity is unknown.
Under [Raft §6](https://raft.github.io/raft.pdf#page=11), recover the effective membership from the anchor and durable suffix before voting, even if SQL redo is blocked.

Conversely, replacing rejected WAL while retaining its pages can leave apparently matching logs on a dirty installation.
Startup may refuse recovery. Matching WAL alone proves neither successful startup nor correct files.
Persist quarantine **before** replacement. Preserve target WAL for repair or rebuild from trusted state.
The [former-primary decision](../decisions/former-primary-rejoin.md) does not by itself cover every speculative follower.
The [bootstrap decision](../decisions/follower-bootstrap.md) remains proposed.

### Q17-H. Publication tracking can start too late

The WAL inserter [releases the insertion lock](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L948-L955)
before [returning its end position](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L1073-L1090).
Pause X there. Let Y flush through both and publish. Registration after return alone can miss X.
Require gap-free classification through the target and race-safe matching with completion, including completion before classification.
This tests CR2's existing requirement. It does not refute it.

**Sources:** Q17 §§1–3 and 7–8, PostgreSQL sources linked above, [Raft election and commitment rules](https://raft.github.io/raft.pdf#page=8), the rejoin policy and the bootstrap proposal.

## 3. PostgreSQL 18.0 checks

**Scope.** Stock PostgreSQL 18.0 on one host. No Raft code, modified snapshots, injected network faults or throughput measurements.
Each run used a fresh `initdb --no-locale -A trust` in a private directory, Unix sockets only, with default WAL durability.
The results below describe the final completed runs. XIDs and LSNs identify those runs, not required constants.

### Publication, logical output and a dependent write

Use A on port 54471 and B on 54472. Set `wal_level=logical`, `track_commit_timestamp=on`, `max_prepared_transactions=10`,
`synchronous_commit=local` and `synchronous_standby_names='missing'`. Other sessions use the local default unless noted.
Create `t(i int primary key)`, sequence `s` and publication `pub` for `t` on A.
Initialize B with `pg_basebackup -R -X stream -c fast`. Confirm `walreceiver|async` on A. Create logical slot `test` with `pgoutput` on A.

1. In a separate session on A, set `synchronous_commit=on`. Execute `BEGIN; SELECT pg_current_xact_id(), nextval('s'); INSERT INTO t VALUES (1); COMMIT;`.
   Wait until that backend reports `wait_event='SyncRep'`. Wait until B sees key 1.
2. Read `t` on A and B in new sessions. A returned no rows. B returned 1.
   The following statement on A returned **0**, even though B had just shown 1:

   ```sql
   WITH u AS (UPDATE t SET i = 2 WHERE i = 1 RETURNING *)
   SELECT count(*) FROM u;
   ```

3. During the same wait, before running the dependent update, `pg_last_committed_xact()` on A reported XID 753.
   Sequence `s` returned `last_value=1, is_called=true`. The following query returned four rows for 753, with tags `B`, `R`, `I`, `C`:

   ```sql
   SELECT xid, chr(get_byte(data, 0))
   FROM pg_logical_slot_peek_binary_changes(
       'test', NULL, NULL, 'proto_version', '1', 'publication_names', 'pub');
   ```

4. Insert key 3 in another local-commit session on A. A new snapshot saw only 3.
   Run `ALTER SYSTEM SET synchronous_standby_names=''` and `SELECT pg_reload_conf()` as separate commands.
   The waiting client completed successfully with XID 753 and sequence value 1. A now showed 1 and 3.

This reproduces the [publication gap and wake-up mechanisms](commit-replication-review.md#3-what-an-acknowledgement-proves), not a Raft quorum failure.
B was asynchronous, not a qualified synchronous voter. No leader-authorized horizon protected B.
The [dependent write](../architecture/pipelined-writes.md) did not make B independently evaluate the update.
The logical test used binary `pgoutput`, not the original text decoder example. Its `C` tag is the [protocol commit message](https://www.postgresql.org/docs/18/protocol-logicalrep-message-formats.html).

### A standby SQL snapshot is not a heap visibility oracle

Keep the same two nodes after reload. Hold open `BEGIN; INSERT INTO t VALUES (5); SELECT pg_current_xact_id();` on A.
It returned 755. In another session commit key 6. Wait for B to replay through A's sampled flush position `0/30054A0`.
Run this statement on both nodes, substituting the actual open top-level XID:

```sql
SELECT pg_current_snapshot(), pg_visible_in_snapshot('755', pg_current_snapshot()),
       pg_xact_status('755'), EXISTS (SELECT FROM t WHERE i=5),
       EXISTS (SELECT FROM t WHERE i=6);
```

| Node | SQL snapshot | Helper reports visible | Status | Key 5 | Key 6 |
| --- | --- | --- | --- | --- | --- |
| A | `755:757:755` | false | in progress | absent | present |
| B | `755:757:` | true | in progress | absent | present |

Roll back the open transaction. The [recovery snapshot stores XIDs in `subxip`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/procarray.c#L2381-L2402).
The [SQL snapshot constructor copies `xip` using `xcnt`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/adt/xid8funcs.c#L378-L397).
Its [membership check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/adt/xid8funcs.c#L183-L215) does not reconstruct the recovery array.
This result concerns a diagnostic interface, not disclosure of the row. Compare actual query results against the expected committed view when testing Q17.

### Unanswered rollback of a prepared transaction

Stop B. On A prepare `BEGIN; INSERT INTO t VALUES (4); PREPARE TRANSACTION 'G';` with local commit.
Reset the `ALTER SYSTEM` override, reload, and verify that `synchronous_standby_names` again equals `missing`.
Confirm G in `pg_prepared_xacts`. In a new session set `synchronous_commit=on` and run `ROLLBACK PREPARED 'G'`.
At `SyncRep`, the listing still contained G and `pg_xact_status(transaction::text::xid8)` returned `in progress` in this fresh cluster.
Stop A with `pg_ctl -m immediate`, then restart on its own WAL. The client lost its connection.
The prepared count was zero. Keys 1, 3 and 6 remained.

[Abort status precedes the wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2440-L2457).
[Process-array removal follows the call](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L1559-L1575).
The [SQL status function tests running state first](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/adt/xid8funcs.c#L654-L666).
The restart retained the local abort record. This was not a test of deleting that record or of losing a quorum-protected prepare.

### Physical residue after crash

Use a separate primary on port 54471 with `autovacuum=off`, no replicas and default commit settings.
Create `proof(s text)`, checkpoint and locate its empty file with `pg_relation_filepath('proof')`.
Hold open a transaction that inserts `CR8_ORDINARY_UNCOMMITTED_HEAP_9AF2` and obtains XID 753. Force another checkpoint from a different session.
Read the heap file directly, search for the ASCII marker and count visible rows in another session.
Stop immediately without committing. Restart with the same files and repeat.
Both times the file was 8,192 bytes, the marker started at zero-based offset 8,153 and the query returned zero rows.
The [first field of the page header](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/storage/bufpage.h#L159-L164)
gave page LSN `0/1712398` both times, using the [two-word encoding](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/storage/bufpage.h#L98-L108).
This shows persistence without visibility. It does not show a wrong SQL result, a conflicting branch or a failed rewind.

### A reader can block the replay it needs

Use a new A and B on the same ports. Set `max_standby_streaming_delay=-1`. Use default asynchronous replication.
Create `t(i int)` on A and initialize B with the same streaming backup command.
On B run `BEGIN ISOLATION LEVEL READ COMMITTED; SELECT count(*) FROM t;`. Keep the transaction open.
On A commit `ALTER TABLE t ADD COLUMN j int` and sample `pg_current_wal_flush_lsn()`.
Wait for B's receive position to reach that sample. Inspect `pg_locks` for `t` and B's replay position.

B received `0/30059E0` but replay stood at `0/30003A0`.
`AccessShareLock` was granted and `AccessExclusiveLock` was pending. After the reader rolled back, replay reached `0/30059E0`.
This reproduces the blocking dependency. No actual `ReadIndex` request was present.
The cycle would require that **same** transaction to wait for the later replay position instead of releasing the lock.

**Sources:** Local runs above, [physical persistence analysis](../research/postgresql-internals/speculative-pages.md#4-what-survives-a-partition), [original CR5–CR6 evidence](commit-replication-review.md#cr5-blocker-for-two-phase-commit-an-unconfirmed-abort-can-remove-a-prepare), and PostgreSQL sources linked above.

## 4. Bounded order and membership checks

**Method:** Exhaustive Python enumeration with `itertools.permutations` and `combinations`. Counts are not probabilities.

- **Publication.** Repeat the [original seven-event check](commit-replication-review.md#2-a-publication-majority-does-not-solve-read-routing) with both A and B published before success.
  This extra restriction reproduces the original comparison; Q17 does not generally require B to publish before success.
  Of 5,040 orders, 112 qualified. Seven missed X on A, 25 on C and one on both, matching the original.
  Also require `publishA < readB` to represent Q17's leader publication condition for this one insert.
  Of 84 orders, zero missed on A but 20 missed on C. Add `publishC < readC` for a fresh C read: 64 orders, no misses.
  The added constraints assume the barriers work. They do not prove their implementation.
- **Joint votes.** Enumerate all subsets of the union. Accept a set only when it contains a strict majority of each configuration.
  `ABC` to `BCD` gives 6 qualifying sets of 16. The minimal sets are `BC`, `ABD` and `ACD`.
  `ABC` to `CDE` gives 10 of 32. Six sets pass a union majority but fail the joint test, including `ABD`.
  Each pair of qualifying sets intersects within each example. This checks quorum arithmetic, not transition timing or recovery.
- **Ring membership.** For `n = 3, 5`, permute n distinct top-level XIDs in commit order.
  Use dense ordinal positions only in this check. For `0 <= P <= n`, choose `F` and `S` independently from `0..P`.
  Store commits `(F,P]`. Hide entries above S and compare the remaining replayed set with the first S decisions.
  All 120 and 6,720 cases with `F <= S` matched. Ignoring the floor gave wrong answers in all 60 and 4,200 cases with `S < F`.
  This assumes complete entries and an atomic cut. It omits children, aborts, wraparound, running XIDs, physical damage and crash races.

**Sources:** [Original order constraints](commit-replication-review.md#2-a-publication-majority-does-not-solve-read-routing), [CR7](commit-replication-review.md#cr7-blocker-during-membership-changes-count-the-correct-voters), [ring invariant](../architecture/read-index-mvcc.md#81-state-and-invariant).
