# Research questions and decisions

Q1–Q10 select a design for analysis. They do not establish its safety. Q11 defines the repair policy.
See the [log alternatives and failure tests](research/existing-solutions/consensus-comparison.md#8-log-alternatives-and-failure-tests) for the comparison criteria.

Compare two representations under the same Raft election and durability rules. This separates the protocol choice from the storage choice.
The [Raft state mapping](architecture/raft-state-mapping.md) translates the paper's state, entries, RPCs and snapshots into the native-WAL candidate.

The [architecture design questions (RU, draft)](architecture/design-questions.ru.md) capture four topics from the 2026-12-22 sync: uncommitted leader state, WAL delivery and replay, client access, and initial state transfer through Raft snapshots. Proposed models in that document are not accepted decisions.

## Q1

**WAL headers (decided for study).** Preserve existing WAL record and page headers. Allow new WAL record types for consensus events.

## Q2

**Log position (decided for study).** Investigate complete record end LSNs as log positions first. Fall back to sequential Raft indexes if LSNs cannot meet the protocol requirements.

## Q3

**Election terms (decided for study).** Keep election terms independent of PostgreSQL timelines.

## Q4

**Storage (decided for study).** Prefer existing storage mechanisms. Evaluate `pg_control` for node-local election state, shared system catalogs for cluster configuration, WAL records for replicated consensus events and shared memory for reconstructible runtime state.
Use a dedicated metadata file only if these mechanisms prove insufficient.

## Q5

**Entry boundaries (decided for study).** In the native WAL design, treat each complete record as one logical entry.
Batch entries for transport and flushing.

## Q6

**Term start (decided for study).** A newly elected leader must append a term-start record before accepting writes.
This proposed record serves as the current-term no-op. Appending it locally does not establish quorum commitment.

## Q7

**Resource manager (decided for study).** Use a dedicated WAL resource manager (`RM_RAFT_ID`) for Raft term and membership records.
It defines how to interpret, describe and replay these records. Emit them only when Raft is enabled.
The Raft engine handles elections, replication, quorums and membership decisions. It must read consensus records independently of ordinary WAL replay.
Keep existing record and page header layouts. Check compatibility with older readers separately.
PostgreSQL [dispatches records by resource manager ID](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlogrecovery.c#L1992-L2000).
Its [registration rules](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/include/access/rmgrlist.h#L18-L28) warn that a new manager may require a WAL page magic change.

**[Extension or core?](architecture/extension-feasibility.md)** The dedicated manager need not be built in.
PostgreSQL's [test extension registers a custom manager during preload](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/test/modules/test_custom_rmgrs/test_custom_rmgrs.c#L41-L73).
The [preload requirement](https://www.postgresql.org/docs/18/custom-rmgr.html) also applies to recovery from backups containing these records.
Registration only controls records with the custom ID. It does not intercept ordinary transaction records or control when recovery reads them.
Compare an extension on stock PostgreSQL, an extension with narrow core changes and a built-in implementation.
For each, identify where it can enforce the [visibility and restart tests](research/existing-solutions/consensus-comparison.md#3-where-visibility-can-escape), persist local votes and restrict replay before promotion.

## Q8

**Term map (decided for study).** Keep a term-to-WAL-position map in shared memory. Rebuild it after restart from durable metadata and retained WAL.

## Q9

**Checkpoint state (decided for study).** Preserve the last included position, its term and the effective voter configuration across checkpoint and WAL recycling.
Include both voter sets during a joint change. Investigate extension-compatible storage before changing the checkpoint format.

## Q10

**Prefix matching (decided for study).** Use `(entry term, record end LSN)` as the candidate matching key. Verify that equal keys imply identical records and prefixes in the same group.
Retain sequential indexes as a fallback if the model cannot establish this property.

## Q11

**Decided. [Stop and rewind a divergent former primary](decisions/former-primary-rejoin.md).**
Use the same fenced rejoin procedure after a network partition or a shutdown. Rebuild if rewind is unsafe.
Test a crash after a local page write but before quorum commitment. Repeat after a checkpoint and with the archive unavailable.
Verify that successive promotions cannot reuse a timeline ID when the first promotion's history is missing.

## Q12

**Open. [Can admission control limit the cost of divergence?](research/postgresql-internals/commit-replication.md#q12-limit-the-cost-of-divergence)**
Measure the uncommitted WAL gap, outstanding work and checkpoint distance. Test progress under buffer pressure and loss of quorum.

## Q13

**Open. [When is rewind cheaper than rebuilding a former primary?](research/postgresql-internals/commit-replication.md#q13-estimate-rewind-versus-rebuild)**
Compare safe rejoin time and leader I/O under different workloads. Include scan, copy, sync and replay. Measure failover latency separately.

## Q14

**Open. [Can a modified server keep rejected changes out of persistent storage?](research/postgresql-internals/speculative-pages.md#6-implications-for-rejoin)**
Stock PostgreSQL can persist these changes. Determine whether restart and bounded replay could replace rewind without blocking buffer allocation or shutdown.
The separate PostgreSQL 18.7 [source study](research/postgresql-internals/pre-raft-commit-state.md) ([RU](research/postgresql-internals/pre-raft-commit-state.ru.md)) separates visibility, memory, page writes, auxiliary state and recovery. It gives conditional repair/prevention alternatives; complete persistence coverage and progress for rewind-free reuse remain unproved. Q11 is unchanged.

## Q15

**Researched, [bootstrap proposed](decisions/follower-bootstrap.md). How should a new or lagging follower obtain a consistent database state and the remaining WAL?**
The [follower bootstrap study](recovery/follower-bootstrap.md) compares WAL catch-up, full and incremental backups, and transfer from another replica.
In a later [PostgreSQL 18.0 donor comparison](experiments/reusable-snapshots.md#4-local-donor-comparison), four `pgbench` clients wrote to A with B as the only synchronous standby.
Three runs per condition compared no backup, one streamed backup from A and one from B on the same host.
The separate [reuse test](experiments/reusable-snapshots.md#reuse-experiment-with-replay-paused) restored two copies of each donor's backup, including one taken while B's replay was paused.
The snapshot boundary, crash-safe installation and retention budget need validation before acceptance.

## Q16

**Researched, design open. Can native MVCC and synchronous replication represent Raft commitment without duplicate state?**
[Leader-only speculative replay](architecture/speculative-replay.md) records the six-step proposal and checks upstream wait queues, WAL feedback and recovery.
The [follower read study](architecture/follower-reads.md) compares local, historical and quorum-confirmed reads across replicated systems.
A safe read index alone cannot hide a speculative suffix.

## Q17

**Researched, design open. Can ReadIndex and native MVCC protect reads during speculative replay?**
[Hybrid follower reads](architecture/read-index-mvcc.md) compares replay gates, XID exclusions, commit LSNs and separate views.
Two PostgreSQL 18.0 experiments show where ordinary snapshot filtering is insufficient.
The [capacity policy](decisions/speculative-list-capacity.md) applies only to this candidate.
Test the [dependent write case](architecture/pipelined-writes.md) with the [revised review controls](reviews/commit-replication-recheck.md).

## Q18

**Open. [Can a fresh read avoid waiting for publication gaps?](architecture/publication-and-promotion.md#q18-can-a-fresh-read-avoid-waiting-for-publication-gaps)**
Compare a complete prefix, ordered publication and a leader snapshot with unpublished XIDs.

## Q19

**Open. [How should a follower resolve a read waiting for its own lock?](architecture/publication-and-promotion.md#q19-how-should-a-follower-resolve-a-read-waiting-for-its-own-lock)**
Check standby conflict cancellation during a ReadIndex wait after committed DDL.

## Q20

**Open. [Can a new leader certify the inherited suffix using only native WAL?](architecture/publication-and-promotion.md#q20-can-a-new-leader-certify-the-inherited-suffix-using-only-native-wal)**
Test fenced private recovery and a current-term marker against pre-fork certification.
