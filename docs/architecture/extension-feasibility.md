# Can a PostgreSQL extension enforce physical WAL consensus?

## 1. Decision

**Keep Raft in a preloaded C extension. Change PostgreSQL where it must enforce a Raft decision.**
The worker can determine that a quorum stored a record. It cannot make every backend wait before exposing that transaction.
Nor can it stop startup from replaying a local record before the worker starts.

This review covers [Q1–Q20](../open-questions.md) on PostgreSQL 18.0 with ordinary SQL, native physical WAL and automatic failover.
“Stock” means no server patch. “Core” identifies a missing guarantee for this design, not a requirement to build Raft into PostgreSQL.
“Conditional” depends on the selected policy. These are source-based design conclusions, not results from a working Raft server.

```mermaid
flowchart LR
    W["Matching durable WAL and voter state"] --> E["Extension: elections and quorum decisions"]
    E -->|"History and committed prefix"| C["Core: transaction publication"]
    E -->|"Authority for this request"| S["Core: fresh snapshots"]
    C -->|"Published decisions"| S
    E -->|"Selected history and replay policy"| R["Core: recovery and promotion"]
    R -->|"Completed replay"| S
```

| Responsibility | Classification | Boundary |
| --- | --- | --- |
| [Protocol and WAL mapping](#2-extension-components) | Stock extension | Run elections, count voters, parse WAL, define custom records and exchange messages. |
| [Durable state and retention](#3-persistent-state-and-wal-recycling) | Conditional | Test private files and slots first. Changing `pg_control` or checkpoint formats requires core. |
| [Transaction outcomes and fresh reads](#4-transaction-and-read-boundaries) | Core | Enforce agreement before publication and success. Check read authority before snapshot selection. |
| [Replay, restart and promotion](#5-replay-promotion-and-rejoin) | Core | Control all recovery inputs, the timeline fork and admission of ordinary writers. |
| [Follower SQL](#7-follower-reads-and-speculative-replay) | Conditional | Private replay avoids follower snapshots. Selective replay requires changes to redo and visibility. |
| [Bootstrap and repair](#8-state-transfer-and-repair) | Stock tools plus policy | Copy and repair offline. Validate history and voting state before reuse. |

[Compare the implementation choices](#6-implementation-choice) and [eight PostgreSQL designs](../research/existing-solutions/consensus-comparison.md#5-physical-wal-precedents) before selecting hooks.
A shared LSN alone cannot prove leadership or identify the branch.

**Sources:** [Postgres Pro BiHA documentation](../research/existing-solutions/biha.md#2-extension-and-core) describes a preloaded extension, a worker and core patches.
Its [election and write thresholds](../research/existing-solutions/biha.md#3-three-different-thresholds) do not by themselves guarantee a durable WAL majority.
Compare its integration model with [Neon's quorum feedback](../research/existing-solutions/neon.md#2-sql-and-page-server-progress) and [PolarDB's page-write checks](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes).

## 2. Extension components

**Process model.** An extension can [register a worker at preload](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/postmaster/bgworker.h#L114-L118), [use shared memory and select a startup stage](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/postmaster/bgworker.h#L49-L82).
The earliest worker [cannot request a database connection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/postmaster/bgworker.c#L651-L660).
It can run a protocol loop. It cannot depend on SQL catalog queries to find the voters before recovery.
Starting a worker also does not force the startup process to wait for its result.

**Protocol ownership.** Implement timers, votes, peer progress, retries, batching and request-bound read rounds in the worker.
Use the [Raft message rules](raft-state-mapping.md#3-messages). Compare the last durable entry term before comparing positions.
Count only distinct voters in the applicable configuration. During a joint change, require a majority in each set.
Apply the same [membership rule](raft-state-mapping.md#4-membership-and-snapshots) to elections, writes and fresh reads.
An SQL view can report the result. It cannot determine which votes count before recovery.

**Transport.** Keep physical streaming for bytes where possible. The [stock receiver status message](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walreceiver.c#L1132-L1138) contains:

```c
	pq_sendint64(&reply_message, writePtr);
	pq_sendint64(&reply_message, flushPtr);
	pq_sendint64(&reply_message, applyPtr);
```

None identifies a voting round or the term of the matching entry. A separate extension message can carry that evidence.
Count a durable match only after verifying the complete prefix on the selected history. Keep application feedback separate.
Changing the built-in message format would require core changes. A separate channel avoids that requirement.
It does not solve [sending the first term marker during promotion](#5-replay-promotion-and-rejoin).

**Records.** PostgreSQL's [test module](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/test/modules/test_custom_rmgrs/test_custom_rmgrs.c#L41-L73) registers its own record handler.
The [registration checks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/rmgr.c#L113-L127) require a custom ID, preload and an unused slot.
An extension can therefore own the proposed term and configuration records. It cannot register a replacement for the existing transaction manager through this API.
Install the handler on every node and recovery environment that may encounter these records.

**Parsing.** A worker can supply [a WAL page reader](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogreader.h#L15-L28) and use [the decoded record boundaries](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xlogreader.h#L199-L207).
Use PostgreSQL's own [alignment, continuation and segment switch rules](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogreader.c#L849-L882).
Do not calculate the next position by adding one or the raw record length.
The [previous-record link check](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogreader.c#L1173-L1185) checks a location, not the full contents of the preceding history.

**Q10 proof obligation.** Two different records of equal aligned length can end at the same LSN.
The matching rule must follow from one writer per term, an immutable prefix and no position reuse within a term.
Test a writer restart after a partial flush and a restored copy with stale term state.
If the model admits equal keys with different prefixes, reject the rule. Sequential indexes also need safe writer identity and persistence.

**Sources:** PostgreSQL 18.0 worker, registration and WAL reader code linked above; [custom WAL resource managers](https://www.postgresql.org/docs/18/custom-rmgr.html); [Neon election and term history](../research/existing-solutions/neon.md#3-election-and-fencing).

## 3. Persistent state and WAL recycling

Three kinds of metadata have different recovery rules:

| State | Where to test it | Recovery requirement |
| --- | --- | --- |
| Node identity, current term and vote | Core-owned control fields or an extension-owned durable file | Persist term and vote before replying. Never copy a different voter's identity or roll back a promised term. |
| Last included record end, entry term and membership at that boundary | A durable consensus snapshot associated with a recovery point | Include both voter sets during a joint change. Keep the prior snapshot and its WAL until the new pair is recoverable. |
| Term lookup map, current progress and SQL views | Shared memory and SQL projections | Rebuild from the snapshot and complete records. Reconfirm authority before serving traffic. |

**Why existing storage is difficult.** The [checkpoint structure](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/catalog/pg_control.h#L30-L43) also resides in the control file.
Changing it requires a control version change. The [active control structure has a 512-byte safety limit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/catalog/pg_control.h#L241-L264), despite the larger physical file.
Do not treat padding as an extension API. A variable-size voter list belongs outside this fixed structure.
For the extension alternative, PostgreSQL's [durable replacement routine](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/file/fd.c#L779-L849) illustrates file and directory synchronization.
It does not define the [backup and rewind policy for local identity](replication-reliability.md#8-can-wal-serve-as-the-raft-log).

**Why a checkpoint is not a consensus snapshot.** PostgreSQL [writes a fixed checkpoint payload](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L7248-L7257), [updates the control file](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L7300-L7308), then [evaluates retention and removes old segments](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L7360-L7375).
Its redo start is not proof of the last quorum decision.
An extension could maintain a separate snapshot and retain WAL with a physical slot. The [slot retention cap](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L8005-L8027) can invalidate that assumption.

Use a dedicated retention slot for the experiment. [Sender feedback can advance the active physical slot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/walsender.c#L2497-L2503).
That feedback says nothing about the durability of a replacement consensus snapshot.
Advance the retention floor only after verifying the replacement. Retain any earlier WAL needed for backup or repair.

**Proposed restart test for Q8 and Q9.** Change the voters from ABC to ABD. Checkpoint while both majorities still apply.
Crash before and after each snapshot replacement and retention update. Restart with the archive offline.
Rebuild the term map from the last valid snapshot and retained WAL. Distinguish pending configuration records from effective membership.
If evidence is incomplete, refuse to vote or promote until the node obtains a verified state.
Only add a core retention interface if the independent snapshot and slot design cannot meet this test.

**Sources:** PostgreSQL 18.0 checkpoint, control file and storage code linked above; [joint membership](../research/existing-solutions/consensus-comparison.md#membership-and-joint-consensus), [PolarDB metadata storage](../research/existing-solutions/polardb.md#2-from-follower-disk-to-committed-wal).

## 4. Transaction and read boundaries

See [how PostgreSQL changes a page before WAL insertion](../research/postgresql-internals/wal-emission.md) and why local durability and SQL visibility need separate checks.

**The ordinary transaction callbacks miss the required interval.** PostgreSQL invokes [pre-commit callbacks](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2273-L2281) before [commit processing](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2360-L2366) inserts the [final commit record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1439-L1448).
At that point the extension cannot wait for the record's end LSN. The [commit callback runs after removal from the active transaction array](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2384-L2408).
Delaying the network reply then cannot keep the row invisible.

The [existing synchronous wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1547-L1557) has useful timing:

```c
	if (wrote_xlog && markXidCommitted)
		SyncRepWaitForLSN(XactLastRecEnd, true);
```

Locks remain held and the transaction still appears active. But [settings can skip this wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L178-L187), and [cancellation can end it](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L300-L325).
[Neon converts quorum progress to standby feedback](../research/existing-solutions/neon.md#2-sql-and-page-server-progress). That is useful for a prototype but does not close these paths.
[PolarDB waits earlier on its synchronous path](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes). Its asynchronous branch needs a separate test.

**Required behavior:** Before releasing visibility or returning success, check the decision's end LSN against the committed prefix of the correct history.
An ordinary cancellation must not release that barrier. If the primary loses authority after local commit, stop it from serving the divergent state.
The client outcome can be unknown. Do not report a rollback that did not occur.
This rule also needs [restart enforcement](#5-replay-promotion-and-rejoin), because local transaction status can already exist.

**Two-phase commit.** The [transaction event list](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/xact.h#L128-L135) lacks distinct prepared-resolution callbacks.
Test the same decision rule at [prepare](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L1230-L1254), [commit prepared](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2365-L2382) and [rollback prepared](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/twophase.c#L2440-L2457).
Use each decision's own WAL position. Verify that another backend cannot resolve an unconfirmed prepare.

**Fresh reads.** A portal can [select a snapshot before executor startup](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/tcop/pquery.c#L475-L518).
The [executor hook](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/executor/execMain.c#L122-L137) cannot make that snapshot newer.
Check leadership and local visibility before [initial snapshot selection and Read Committed refresh](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L315-L344).
Preserve fixed transaction snapshots. An [imported snapshot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/utils/time/snapmgr.c#L528-L542) intentionally represents a different observation point. Define its contract separately.

**Q18: publication is separate from commitment.** Suppose X ends at 100 and Y at 150. A snapshot can see Y while X remains active.
The [publication example](publication-and-promotion.md#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps) shows why the greatest published LSN is insufficient.
A worker can scan decisions in WAL order. Core must coordinate publication with the snapshot that uses the result.
Registering only after insertion returns can [miss an earlier writer](../reviews/commit-replication-recheck.md#q17-h-publication-tracking-can-start-too-late).
Compare waiting through a fixed target, ordering publication and sending a consistent set of unpublished XID trees.
The last option also needs [physical version protection](#7-follower-reads-and-speculative-replay).

**Other outputs.** A custom output plugin can restrict its own stream. It cannot control all plugins or SQL outcome queries.
SQL decoding [processes the record before checking the limit](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/logical/logicalfuncs.c#L262-L273) and can [advance the slot](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/logical/logicalfuncs.c#L285-L291).
The [stock experiment](../reviews/commit-replication-recheck.md#publication-logical-output-and-a-dependent-write) observed output before SQL publication.
If these interfaces remain available, protect final output, consumption and [authoritative outcome queries](../reviews/commit-replication-recheck.md#q17-e-outcome-queries-can-contradict-a-protected-scan) separately in core.
Otherwise explicitly exclude them from the prototype. Define nontransactional sequences and diagnostics separately.

**Sources:** PostgreSQL 18.0 transaction, synchronous replication, two-phase commit and snapshot paths linked above; [read authority](../research/existing-solutions/consensus-comparison.md#4-raft-mechanisms-to-reuse).

## 5. Replay, promotion and rejoin

**Restart without replay.** Check the installed files, local vote and service permissions even after clean shutdown.
[Startup can skip replay](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5887-L5897).
Even during recovery, [resource manager startup depends on finding a record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1736-L1745).
A custom redo callback alone therefore cannot authorize startup.

**Replay.** A filter on the network stream cannot constrain [local crash recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3599-L3606) or [archive and local file lookup](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L4357-L4378).
Streaming uses [receiver flush progress](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3900-L3910).
Core [processes the pending position and transaction IDs](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1976-L1990) before [dispatching to the resource manager](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1996-L2000).
A custom term record cannot stop an earlier ordinary record. A recovery pause [can lag a record](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1784-L1799).

If unconfirmed WAL enters `pg_wal`, require a decision before the [common apply step](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1827-L1841).
For committed-only replay, check that the record belongs to the selected history and ends within the agreed prefix.
For [speculative replay](#7-follower-reads-and-speculative-replay), require explicit permission for the operation and protect its effects before redo.
Wait for new evidence when the record is ahead. Do not interpret that wait as end of WAL.
When the branch changes, discard stale prefetched records. This check also needs a trusted starting state. It cannot undo pages already on disk.

**Promotion.** The current trigger [still permits local and archive replay](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L3634-L3644).
Startup [selects the timeline and publishes its history](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5987-L6022).
It can then [write required recovery WAL while other processes cannot insert WAL](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6150-L6172).
A background worker waiting for [general WAL permission](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6190-L6210) would race ordinary writers.

**Q6 design implication:** Before the fork, verify the election term, selected branch and exact replay end, even if no next record exists.
Bind the term to the fork durably. Let startup write mandatory recovery WAL and the term marker before admitting ordinary writers.
Require quorum commitment of that marker and recheck authority before admitting writes. This is a proposed strengthening of Q6.
Test a crash after the fork but before marker commitment. The worker must be able to replicate the marker while ordinary writes remain disabled.
Do not assume the normal primary sender can already run: its [flush position reader assumes recovery has ended](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6533-L6552).

**Q20 remains open.** A winner can need a current-term record to certify inherited WAL.
Waiting for certification before replay can prevent startup from reaching the point where it can write that record.
Compare [fenced private recovery and pre-fork certification](publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal).
Neither election nor a timeline change authorizes SQL. Account for mandatory recovery records and timeline history even if the winner crashes.

**Returning primary.** [The rejoin policy](../decisions/former-primary-rejoin.md) allows local page writes but requires fencing and offline rewind or rebuild for divergent files.
Preserve [timeline and target WAL evidence](../research/existing-solutions/neon.md#7-what-changes-with-local-postgresql-data-files) before truncation. A startup replay limit alone cannot repair a page.
[PolarDB's buffer checks](../research/existing-solutions/polardb.md#3-sql-visibility-and-page-writes) remain an alternative for Q14.

[BiHA's repair procedure](../research/existing-solutions/biha.md#6-repair-and-restore) illustrates a narrower optimization: trim a suffix only after verifying that it contains redundant heartbeat records alone.
Do not extend this exception to arbitrary WAL. Test a crash during repair and preserve the original evidence until recovery succeeds.

**Sources:** PostgreSQL 18.0 recovery and WAL paths linked above; [PolarDB rejoin](../research/existing-solutions/polardb.md#6-replay-and-rejoin), [Neon bootstrap](../research/existing-solutions/neon.md#5-recovery-and-bootstrap).

## 6. Implementation choice

| Design | What it can demonstrate | Remaining cost |
| --- | --- | --- |
| Preloaded extension on stock PostgreSQL | Custom WAL records, worker elections, term lookup and quorum feedback | No verified way to enforce all [visibility](#4-transaction-and-read-boundaries) and [recovery](#5-replay-promotion-and-rejoin) rules with unrestricted SQL and ordinary physical WAL. |
| Extension with narrow core support | Keep consensus decisions in the worker. Enforce them where core controls visibility and recovery. | Define failure behavior if the worker dies or stalls. Provide durable local state before voting. |
| Built-in implementation | Use the same enforcement points and own startup, control file and checkpoint changes directly. | Larger upstream change. Still requires protocol verification and recovery tests. |

**Recommendation:** Model the second design first. Treat these as four required behaviors, not a proven minimum number of hooks:

1. Hold transaction and prepared decisions until agreement.
2. Verify authority and local visibility before fresh snapshots. Protect other supported outputs separately.
3. Validate startup and enforce the chosen replay policy across all sources when unconfirmed WAL is local.
4. Guard the fork and the transition to normal writes.

Storage changes depend on [the snapshot and retention experiment](#3-persistent-state-and-wal-recycling). Page-write changes depend on [the rejoin policy](#5-replay-promotion-and-rejoin).
If enforcing these rules requires exposing recovery internals or waiting while holding critical locks, compare a built-in implementation before adding more callbacks.

**Loss of authority.** PostgreSQL [caches permission to insert WAL after recovery](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6420-L6449):

```c
	LocalXLogInsertAllowed = 1;
	return true;
```

This permission does not expire with a Raft term. A startup check cannot fence an existing session after a partition.
If the worker stalls, do not release new decisions on a timer or reuse a previous read confirmation.
Reject stale responses after a worker restart or term change. Reconstruct durable state before resuming.
The [Q12 admission limit](../open-questions.md#q12) can reduce wasted work. Extension metrics can estimate lag.
A strict bound needs coordination with all producers of WAL and must leave room for recovery to progress.

**First discriminating test:** Isolate A before a commit reaches B or C. Cancel A's synchronous wait and query from a second session.
Restart A without the archive. Let B and C elect a new leader. Check for premature success, visible unconfirmed rows, unsafe replay and early admission of writes.
Repeat with two-phase commit and a checkpoint during a membership change. These tests are proposed, not executed.

**Sources:** [Agreed requirements](replication-reliability.md#7-agreed-research-scope), [extension components](#2-extension-components), [transaction boundaries](#4-transaction-and-read-boundaries), [recovery boundaries](#5-replay-promotion-and-rejoin).

## 7. Follower reads and speculative replay

The extension can obtain a request-bound `ReadIndex` and wait for progress. It cannot turn that lower bound into a safe snapshot.
For example, a read must include position 100. Replay has already applied an uncommitted transaction at 110.
Waiting for 100 does nothing to hide 110. Even [explicitly stale reads](follower-reads.md#5-which-read-contract-fits-postgresql) must exclude it.

| Candidate | Stock capability | Required enforcement |
| --- | --- | --- |
| Committed-only replay | Use ordinary recovery snapshots at an authorized, physically consistent cut. | [Bound redo](#5-replay-promotion-and-rejoin). For fresh reads also check authority, publication and completed replay before capture. |
| [Q16: private replay](speculative-replay.md) | Set [`hot_standby=off`](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/doc/src/sgml/config.sgml#L4974-L4986) to close standby SQL. No follower XID filter is needed. | Fence other outputs, reject unsafe redo and validate the files before promotion or donation. |
| [Q17: selective replay](read-index-mvcc.md#8-in-memory-speculative-transaction-list) | Allocate a fixed list in shared memory. Track leader notices and request IDs. | Coordinate redo, list updates, snapshot capture and physical version retention. Refuse reads when coverage is incomplete. |

**Why polling is insufficient.** [Commit redo removes a transaction tree from recovery tracking](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L6186-L6208)
before [completed replay advances](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1980-L2021).
A worker observing only completed replay can register exclusions too late. Protect the transition and copy excluded XID trees into each snapshot.
Include cached and transferred snapshots or reject unsupported cases. A pointer to a reusable list entry cannot preserve a fixed view.

**Why XID filtering is insufficient.** An [index-only scan can skip the heap](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/executor/nodeIndexonlyscan.c#L161-L170).
Nor can a snapshot restore a truncated relation. The [stock experiments](read-index-mvcc.md#4-two-postgresql-180-experiments) demonstrate both limits.
Delay unsafe operations or maintain a separate readable copy. Protect the oldest admissible view even between readers.

**Capacity and Q19.** Under the [Q17 capacity policy](../decisions/speculative-list-capacity.md), reject new reads with a retryable error.
Keep receiving and flushing WAL. Drain protected views before losing coverage. The proposed bypass permits only certified private replay.
Rebuild coverage before reopening. This is not permission for the uncertified promotion step in Q20.

A reader can [hold the lock its next statement needs redo to acquire](publication-and-promotion.md#q19-how-should-a-follower-resolve-a-read-waiting-for-its-own-lock).
Use an interruptible wait. Test [existing standby conflict handling](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/ipc/standby.c#L653-L670) with finite and unlimited delays.
Verify lock release and retry behavior before proposing a lock-manager change.

**Sources:** [Q17 review and controls](../reviews/commit-replication-recheck.md#2-new-challenges-and-controls), [Q18–Q20](publication-and-promotion.md), PostgreSQL recovery and executor paths above.

## 8. State transfer and repair

**Stock tools, outside a running extension.** A worker can select a qualified donor and verify consensus metadata.
Use `pg_basebackup`, a trusted repository or retained WAL for [bootstrap](../recovery/follower-bootstrap.md).
An offline installer must create independent writable copies. The [reuse experiment](../experiments/reusable-snapshots.md) demonstrated physical recovery, not consensus admission.
Keep the donor role separate from leadership. A fast donor with speculative files is not automatically eligible.

**Installation and PITR.** Bind the image to its system identity, history, recovery requirements and committed boundary.
Verify the required WAL through a consistent recovery point. Do not equate backup start with a consensus snapshot.
The [base backup excludes replication slot contents](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/backup/basebackup.c#L151-L164).
Reestablish retention explicitly. Preserve recipient voting promises separately. A restored historical copy must not vote as the donor.
Install custom WAL handlers for recovery without enabling live participation. Require a separate admission decision after PITR.

**Q11–Q15.** Keep divergent files offline. [`pg_rewind` can start single-user recovery on an unclean target](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L321-L341).
Apply the fence there too. Rebuild if history, required WAL or a safe repair path is missing.
Measure repair time separately from failover. The accepted policy does not require changing every page write.
The [Q14 alternative](../research/postgresql-internals/speculative-pages.md#6-implications-for-rejoin) would require core storage enforcement and progress tests under buffer pressure.

**Sources:** [Rejoin decision](../decisions/former-primary-rejoin.md), [bootstrap proposal](../decisions/follower-bootstrap.md), [repair and election evidence](../reviews/commit-replication-recheck.md#q17-g-rebuild-must-preserve-election-evidence), PostgreSQL backup and rewind paths above.
