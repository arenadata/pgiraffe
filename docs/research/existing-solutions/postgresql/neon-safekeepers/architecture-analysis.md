# neondatabase/neon: architecture analysis

English | [Русский](architecture-analysis.ru.md)

2026-12-18; `fa504217c61bbcaf5c512d75830564541f917f8f`. Focused source review; complete lifecycle audit remains unfinished.

The [six-question analysis](#six-architecture-questions) extends the focused recheck below.
It follows [WAL commitment and page ingest](#1-wal-head-commit-and-apply),
[client failover](#2-primary-change-and-clients), [bootstrap](#3-initial-state-and-catch-up),
and [membership](#4-membership-change). It separates [transport](#5-transport-and-operating-modes)
from [the consensus payload](#6-consensus-payload-and-application). See the [architecture diagram](architecture-overview.md).

## Scope and state

Paxos-derived WAL acceptor/proposer protocol, not vanilla Raft. Compute executes PG SQL; walproposer sends raw physical WAL to safekeepers; pageserver materializes committed history. Stable control file holds term/generation/history and horizons, separate from WAL. no_sync disables durability and must be excluded from a durable-quorum claim. PostgreSQL16 dependency is exact gitlink a42351fcd41ea01edede1daed65f651e838988fc; prior dependency fetch contains selected files, not a fully initialized PG build.

Sources: [safekeeper/src/control_file.rs:195–230](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/control_file.rs#L195-L230).

## Vote, ancestry and restart

Vote flushes received WAL, persists higher term before reply, and returns term history plus durable end. Elected validates common history and refuses truncation below committed LSN; physical truncate happens before adopting/persisting proposer history. PhysicalStorage::new scans valid end-of-WAL from persisted commit boundary, initializes flush to that end under the startup-directory-fsync assumption, and starts with truncation pending. truncate_wal resets volatile cursors, marks pending, removes later segments, zeroes suffix, syncs file, then clears pending. Error leaves writes prohibited; startup sets pending again, and Elected must clean before Append. Thus interrupted truncation is retried rather than treating dirty suffix as a clean append target. This protects WAL storage, not a compute heap that replayed a rejected suffix.

Sources: [safekeeper/src/safekeeper.rs:1052–1088](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1052-L1088), [safekeeper/src/safekeeper.rs:1134–1259](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1134-L1259), [safekeeper/src/wal_storage.rs:165–224](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L165-L224), [safekeeper/src/wal_storage.rs:526–598](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/wal_storage.rs#L526-L598).

## Append, commitment, materialization

Append checks generation/term/sequential position before writing; flush-required reply follows storage flush. Batched no-flush ingestion is distinct from durable feedback. update_commit_lsn takes max known certificate then min(local flush); crossing cached term_start forces control flush, otherwise persisted commit may lag in-memory commit until periodic persistence. Restart can recover accepted WAL beyond old certificate and must learn commitment again. Proposer quorum ignores feedback below current term start; joint generation computes both set quorums and takes minimum. Ordinary WAL sender caps at commit_lsn; recovery serving may expose flush_lsn for protocol repair. These are different consumers and must not be conflated.

Sources: [safekeeper/src/safekeeper.rs:1262–1385](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/safekeeper.rs#L1262-L1385), [pgxn/neon/walproposer.c:1988–2035](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1988-L2035), [safekeeper/src/send_wal.rs:707–735](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L707-L735).

## PG visibility, reads, membership and clients

walprop_pg_process_safekeeper_feedback maps quorum commitLsn to write/flush; pageserver disk_consistent_lsn maps to apply. ProcessStandbyReply releases native SyncRep waiters, and promote configures walproposer as synchronous standby. Ordinary synchronous PG16 commit waits before ProcArrayEndTransaction. This is not a request-bound SQL ReadIndex or proof for canceled/disabled waits and old snapshots. Compute replacement/basebackup, pageserver ingest/publication, retention deletion, generation administrator transitions and host-pause fencing were not fully traced here. Their absence from this narrow proof is not evidence that production Neon lacks them. Lost reply and SQL retry identity remain separate client obligations.

Sources: [pgxn/neon/walproposer_pg.c:2159–2203](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2159-L2203), [compute_tools/src/compute_promote.rs:90–105](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/compute_tools/src/compute_promote.rs#L90-L105).

## State ownership and recovery

| State and owner | Durability | Mutation / allowed regression | Recovery / snapshot |
| --- | --- | --- | --- |
| Control; safekeeper | Durable rename unless no_sync | Term/history/generation; stable | Control load; no SQL snapshot |
| WAL segments; storage | Flush ACK after sync | Sequential append; selected suffix truncate | find_end_of_wal; pending truncate |
| inmem commit_lsn; timeline | Periodic/control term-crossing flush | Monotonic within process | May restart at older persisted certificate |
| Pageserver materialization | Separate downstream store | Safekeeper send cap is established; pageserver publication not traced | Full pageserver snapshot/bootstrap/recovery not traced |

## State and crash windows

Ownership and durability are separate: WAL/ledger payload, local term/vote, commit certificate, applied/materialized state and PGDATA are not one atomic write. Losing volatile cursors is safe only when recovered from authoritative history. The table records the limits of established evidence.

| Requirement → path | Persistence/error/restart → evidence status |
| --- | --- |
| Stable term → control file | Durable rename unless no_sync; established|
| Accepted WAL → flush ACK | Write/record/flush distinct; established normal path|
| Crash during truncate → pending flag | Set on boot and error, clean before writes; established|
| Commit certificate → pageserver | Serving cap established; full ingest/publication not studied|

## Q1–Q20 answers

| Q | Mechanism or boundary |
| --- | --- |
| Q1 | Native WAL unchanged by acceptor |
| Q2 | Byte LSN, no Raft entry index |
| Q3 | Term history separate from TLI |
| Q4 | Control metadata plus raw WAL and pageserver |
| Q5 | Record-aware durable end, byte transport |
| Q6 | Term-start quorum threshold |
| Q7 | No Raft rmgr required |
| Q8 | Durable acceptor term history; separate from a native PG shared-memory term map. |
| Q9 | Control history/horizons, retention lifecycle partial |
| Q10 | Common history validated |
| Q11 | Acceptor truncates bytes; compute repair separate |
| Q12 | No measured admission bound |
| Q13 | No cost comparison |
| Q14 | Acceptor has no heap; compute proof incomplete |
| Q15 | Basebackup/pageserver bootstrap not fully traced |
| Q16 | Native SyncRep feedback established |
| Q17 | SQL snapshot authority not established |
| Q18 | Pageserver/publication proof incomplete |
| Q19 | Standby conflict/read-lock analysis incomplete |
| Q20 | Term-history selection and current-term threshold |

## Validation and incomplete coverage

No Rust safekeeper/walproposer build, PostgreSQL compute cluster or power-loss test was run. Runtime validation needs the pinned Rust workspace plus the corresponding patched PG dependency; the selected PG16 files were fetched earlier, not a fully initialized build. Rust/Cargo were absent from PATH and no isolated toolchain was installed. Source normal/error/restart traces do not replace pageserver/compute publication and membership fault campaigns.

[Brief dossier and previously checked sources](README.md).

Native PG comparison: the [PG17.6 SyncRep experiment](../experiments/native-syncrep-boundaries.md) distinguishes ProcArray wait, standby replay, cancellation and restart. This is a separate coordinator experiment on stock PG, not a test of this integration or its PG revision.

## Acceptor bootstrap closes the startup-sync assumption

The startup sync assumption was followed to start_safekeeper: unless no_sync it opens workdir and calls utils::crashsafe::syncfs before binding the WAL service. Pull bootstrap streams the donor snapshot archive into a temporary timeline, accepts regular files only, syncs each file, syncs the temporary directory, validates control-file version/generation and recovered WAL end, then calls load_temp_timeline. The global map installs CreationInProgress and checks generation tombstones to prevent concurrent resurrection. install_temp_timeline refuses to overwrite an existing corrupt/unloaded directory, syncs tenant/workdir, durable-renames temp to final, then loads and bootstraps the timeline. Failure removes the volatile creation marker and returns error; CreationInProgress is not reported as success. This establishes a concrete acceptor data+metadata installation sequence, distinct from compute PGDATA bootstrap. It does not complete donor-retention pinning or the full post-install membership protocol.

[safekeeper/src/bin/safekeeper.rs:482–500](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/bin/safekeeper.rs#L482-L500), [safekeeper/src/pull_timeline.rs:650–683](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L650-L683), [safekeeper/src/pull_timeline.rs:710–786](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/pull_timeline.rs#L710-L786), [safekeeper/src/timelines_global_map.rs:339–468](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L339-L468), [safekeeper/src/timelines_global_map.rs:723–751](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/timelines_global_map.rs#L723-L751).

## Six architecture questions

These are the [shared survey questions](../analysis-questions.md). They use different numbering from the earlier Q1–Q20 checklist.

### 1. WAL head, commit, and apply

| Boundary | Mechanism | What it constrains |
| --- | --- | --- |
| Local head | WAL bytes can be in compute, in transit, or written at a safekeeper without a durable acknowledgement. | Receipt alone does not count. The proposer sends from compute's local flush frontier. |
| Durable voter head | The safekeeper decodes complete records and synchronizes WAL. It reports the last flushed complete record boundary. | A byte fragment can be on disk without advancing the reported record boundary. |
| Proposer commit barrier | Current term-start filter plus the majority flush order statistic. Joint mode takes the lower of the two majority positions. | Controls synthetic write/flush feedback to PostgreSQL. Local WAL flush and upstream delivery can precede this barrier. |
| Local serving barrier | A safekeeper updates its own known commit LSN and caps it at local flush. Ordinary downstream streaming stops there. | Keeps a rejected suffix out of ordinary ingest. Term-qualified recovery can instead read through local flush. |
| Page-server apply | Ingest writes versioned data and metadata, then publishes `last_record_lsn`. Disk and remote consistency advance separately. | A page or backup request can wait for ingest. A synchronous SQL reply based on quorum flush need not wait for page-server persistence. |

The [majority code](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1976-L1985) sorts ascending and takes the lowest position in the highest quorum:

```c
	return responses[mset->len - MsetQuorum(mset)];
```

In the page server, the receiver [commits ingest batches and advances filtered shards](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L473-L497).
`DatadirModification::commit` [writes batches and deletions before it calls `finish_write`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/pgdatadir_mapping.rs#L2908-L2935).
The [writer delegates](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L7976-L7983) to the timeline, which [advances `last_record_lsn`](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L4873-L4878). The timeline [waits on that frontier](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline.rs#L1829-L1838). One page-service path [uses a per-request LSN and `not_modified_since` bound](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2206-L2237). That bound [permits a suitable older version](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2279-L2290). Feedback [distinguishes processed, locally persistent, and remote-consistent progress](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L543-L554).

**Recovery and limits.** The elected proposer selects the donor by `(last log term, flush LSN)`. It validates ancestry and can retain an unconfirmed donor suffix. A losing voter truncates its incompatible suffix [with retry-before-write on restart](#vote-ancestry-and-restart). This repairs the acceptor's WAL, not a local PostgreSQL heap. The page-server trace establishes one publication frontier; it does not prove atomic cross-shard visibility, remote persistence, or request-bound SQL authority. The ordinary synchronous primary waits before leaving the active array. Cancellation and weaker settings need separate evidence. See [the fork's visibility trace](../../neon.md#8-extension-or-core).

**Sources:** [WAL and durability](../../neon.md#1-wal-and-durability), [SQL and page-server progress](../../neon.md#2-sql-and-page-server-progress), [election and fencing](../../neon.md#3-election-and-fencing), and the page-server implementation above.

### 2. Primary change and clients

**Vendor documentation.** The hosted service monitors and replaces compute. The proxy uses the endpoint ID to route a new PostgreSQL connection. An existing session does not migrate; the client or pool reconnects and recreates required state. Do not retry an uncertain `COMMIT` as a new operation. Resolve it by durable request identity at the authoritative endpoint. See [client scenarios and retry](user-experience.md).

**Verified mechanism and boundary.** A higher term fences stale appends. A proposer that receives a higher-term reply exits; this alone does not terminate SQL service. A partition can prevent the reply. The inspected paths do not establish how a hosted endpoint fences new snapshots on a live, isolated compute.

**Sources:** [Original client and failover trace](../../neon.md#9-four-architecture-questions), [election and fencing](../../neon.md#3-election-and-fencing).

### 3. Initial state and catch-up

**Replacement primary.** Compute first checks a majority for matching commit and flush positions. If the shortcut fails, standalone `--sync-safekeepers` elects a history and synchronizes the term start before base backup. The [original bootstrap trace](../../neon.md#5-recovery-and-bootstrap) lists the early exits and the wait for surviving voter commit reports. A request at an explicit LSN waits for page-server ingest and checks the GC scope [before starting COPY output](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L2698-L2720). The [gRPC handler has the same LSN guards](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/page_service.rs#L3759-L3777). The ordinary proposer then checks the adjusted term-start and local redo positions, subject to the documented source exceptions.

**Empty voter.** A donor retains the WAL required for the transfer and checks its term before completing the archive. The receiver syncs and validates temporary files and publishes the directory durably. Subsequent stream recovery verifies the common term boundary; append rejects gaps. If a necessary segment is missing locally, a configured remote store can supply it. Missing data from both sources blocks that copy or recovery path. See [the original donor and reader trace](../../neon.md#9-four-architecture-questions) and [the installation trace](#acceptor-bootstrap-closes-the-startup-sync-assumption).

**Limit.** These are two different copies. The primary's backup fixes its start point; it does not add a voter. A pulled voter timeline does not by itself change the quorum. The bootstrap shortcut still needs a caller guarantee about joint configurations. Retention and bootstrap behavior during simultaneous page-server and membership failures remain untested.

**Sources:** [Recovery and bootstrap](../../neon.md#5-recovery-and-bootstrap), [open bootstrap question](../../neon.md#open-questions), and the page-service handlers above.

### 4. Membership change

The controller persists a joint generation, notifies compute, and installs it on an old majority. Generation checks govern message handling. In the joint configuration, the proposer needs an old majority and a new majority for greetings, votes, and WAL commitment. The controller sends a timeline pull to each new-only member. It then verifies that a new majority meets the selected old-set `(last log term, flush LSN)` threshold before persisting the final generation and removing outgoing members.

An unavailable outgoing voter need not acknowledge its removal if the old majority is reachable. A failed pull for a new-only voter can block progress even when both sets have reachable majorities. Before final persistence, abort can restore the old set at a higher generation. After final persistence, retry finishes notifications; abort no longer applies. A different target cannot replace an in-progress migration.

The primary compute proposes WAL and is not one of the removed voters. Reconfiguration can still restart its proposer. Live reconfiguration paths exist; continuous write availability, direct-read fencing, and restart convergence across every crash window remain unverified.

**Sources:** [Membership implementation](../../neon.md#4-membership), [live-change and retry trace](../../neon.md#9-four-architecture-questions).

### 5. Transport and operating modes

| Mode or path | Transfer and wait |
| --- | --- |
| Write compute with safekeepers | The proposer opens a [custom `START_WAL_PUSH` session](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L651-L666). It uses [`PQputCopyData` for framing](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L1325-L1339). Queueing a message is separate from durable quorum feedback. Legacy uses one voter list; joint generation uses two majorities. This is custom physical WAL transport, with native SyncRep for SQL waiting. |
| SyncRep levels on that path | The proposer [reports quorum commit as both write and flush](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2175-L2202). `remote_write` and `on` therefore refer to the same quorum position on this synthetic sender. `remote_apply` uses [minimum page-server `disk_consistent_lsn` across the reported shards](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer_pg.c#L2153-L2165), not SQL replay on another compute. `local` and `off` do not require a remote wait. Hosted setting restrictions are outside this source check. |
| Page-server ingest and protocol repair | Ordinary safekeeper serving uses commit LSN, including the interpreted WAL path. A term-qualified recovery stream may read through local flush. Neither path grants SQL commit permission based on mere delivery. See [the sender selection](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/safekeeper/src/send_wal.rs#L497-L523). |
| Read-only compute | The [replica setup uses `primary_conninfo` and hot standby with safekeeper addresses](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L539-L565). This uses PostgreSQL physical receive/replay downstream and shared page storage. Hosted read replicas are [documented as asynchronous](https://neon.com/docs/introduction/read-replicas#read-replica-architecture); their replay is not a voter acknowledgement. Static compute uses a [fixed recovery target](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L536-L538). |
| No-safekeeper local test configuration | [Compute streams directly to the page server](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/control_plane/src/endpoint.rs#L512-L534). Local setup sets `remote_write` and identifies `pageserver` as the synchronous standby. This test path has no safekeeper vote or durable quorum guarantee. |

The normal compute-to-safekeeper stream is physical and custom. Logical replication is outside this consensus path. `no_sync` also changes the durability promise even when the protocol still counts a majority.

**Sources:** The pinned transport and configuration paths above, [native wait settings](../../postgresql-synchronous-replication.md#2-which-copy-is-durable), and [Neon fork feedback and wait limits](../../neon.md#8-extension-or-core).

### 6. Consensus payload and application

No separate Raft entry index maps to a SQL transaction or WAL record. An append header [identifies generation, term, byte range, commit, and truncate positions](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1587-L1598). Its end is [bounded by a byte count and available WAL](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1670-L1686), so a message need not end on a record boundary. The proposer [reads exactly the range, or no bytes for a heartbeat](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pgxn/neon/walproposer.c#L1697-L1725). `flush_lsn` counts only complete records. Term history is separate metadata; a term can start without a new WAL record on a caught-up voter.

PostgreSQL produces physical WAL while it executes SQL. The protocol agrees on the database change history itself, not only compute assignment or membership. An acceptor stores bytes and tracks commitment. It has no SQL state machine to execute. The downstream page server [ingests interpreted records](https://github.com/neondatabase/neon/blob/fa504217c61bbcaf5c512d75830564541f917f8f/pageserver/src/tenant/timeline/walreceiver/walreceiver_connection.rs#L434-L452) before [publishing ingest progress](#1-wal-head-commit-and-apply). Read-only PostgreSQL recovery is a separate consumer.

**Sources:** Pinned append and ingest code above, [durable record boundary](../../neon.md#1-wal-and-durability), and [term history](../../neon.md#3-election-and-fencing).
