# Where should the Raft process run?

**Architecture draft. Placement is open.** Each node could run Raft in a PostgreSQL background worker or a standalone daemon. In both proposals, Raft sends WAL bytes between nodes through its own protocol. Neither uses PostgreSQL physical streaming, synchronous or asynchronous.

**Proposal A. PostgreSQL starts the worker.** A server restart interrupts its Raft loop.

```mermaid
flowchart TB
    App["Application"] -->|"SQL"| PG
    subgraph A["Node A / PostgreSQL"]
        PG["Backend / publication check"]
        RA["Raft background worker"]
        PG -->|"shared WAL range"| RA
        RA -.->|"latch: quorum progress"| PG
    end
    subgraph B["Node B / PostgreSQL"]
        RB["Raft background worker"]
        RB -->|"local WAL"| Redo["Check history and prefix before redo"]
    end
    RA -->|"custom Raft: term and WAL bytes"| RB
    RB -.->|"durable match"| RA
```

**Proposal B. A supervisor starts the daemon.** The daemon can outlive PostgreSQL. It must revalidate storage and identity before voting.

```mermaid
flowchart TB
    App["Application"] -->|"SQL"| PG
    subgraph A["Node A"]
        PG["PostgreSQL / publication check"]
        RA["Standalone Raft daemon"]
        PG -->|"local socket: WAL bytes"| RA
        RA -.->|"socket: quorum progress"| PG
    end
    subgraph B["Node B"]
        RB["Standalone Raft daemon"]
        RB -->|"local adapter: WAL"| Redo["PostgreSQL: check history and prefix before redo"]
    end
    RA -->|"custom Raft: term and WAL bytes"| RB
    RB -.->|"durable match"| RA
```

**Legend.** Solid arrows carry data. Dashed arrows report progress. Each example shows one peer and one local interface. Other voters are omitted. A durable match counts toward a quorum. PostgreSQL must check agreement and current authority before publication. Recovery must also check WAL read directly from disk.

Compare the [four existing topologies](../../research/existing-solutions/postgresql/approach-comparison.md#appendix-topology-and-channels), [process boundaries](#1-process-boundaries), [failure and restart rules](#2-failure-and-restart-rules) and [tests](#3-tests-that-could-change-the-choice) under the same client guarantees.

**Sources:** [project-principles.md:13–33, priorities](../../project-principles.md#the-cluster-should-behave-like-one-postgresql-server), [project-principles.md:35–45, transport constraint](../../project-principles.md#4-architectural-constraint-implement-replication-through-raft).

## 1. Process boundaries

**Findings.** An early PostgreSQL worker can use shared memory but cannot depend on SQL for startup. Registering it does not make recovery wait. The extension study recommends a worker with core support. Its suggestion to retain physical streaming conflicts with the project constraint above. Only its local integration findings apply here.

Dirac separates external WAL capture, commit waits and disk synchronization. Its hook path requires PostgreSQL changes. Neon combines a proposer worker with external WAL voters. PolarDB separates WAL transfer from agreement on positions. These examples separate responsibilities. They do not establish which process is faster.

**Proposals.** Vary one boundary at a time:

| Boundary | PostgreSQL background worker | Standalone daemon |
|---|---|---|
| Placement | The postmaster starts a preloaded worker. Each PostgreSQL restart interrupts its protocol loop. | A supervisor starts a service per node. The service can remain available while PostgreSQL restarts. |
| Local interface | Publish complete WAL ranges in shared memory. Wake the worker and waiting backends with latches. | Use a local socket for ranges and replies. Compare copying bytes over the socket with shared buffers or reads from retained segments. |
| Deployment | Package the module with the matching server build. Plan a server restart to replace preloaded code. | Package both programs together or run a sidecar. Manage socket access, volume ownership, startup order and compatible interface versions. |

**Protocol, common to both.** One optional native C engine could own elections, membership, peer progress and custom WAL messages. Adapters would supply clocks, storage, network I/O and PostgreSQL notifications. Tag local requests and completions with the process generation, term, history and record end. Reject stale replies after either side restarts.

**Storage, independent of placement.** Compare retained PostgreSQL WAL plus durable Raft metadata with a private Raft journal plus local WAL installation. The former needs protection against recycling until readers release ranges. The latter can duplicate writes and needs a recoverable mapping between copies. Assign one writer to each file. Count a peer only after the matching prefix and required metadata survive restart. A shared buffer is not durable storage.

**Sources:** [extension-feasibility.md:31–54, worker and transport](../extension-feasibility.md#2-extension-components), [extension-feasibility.md:74–92, storage](../extension-feasibility.md#3-persistent-state-and-wal-recycling), [dirac-pg-raft.md:29–50, capture](../../research/existing-solutions/dirac-pg-raft.md#2-deployment-and-wal-capture), [neon.md:30–40, voters](../../research/existing-solutions/neon.md#1-wal-and-durability), [polardb.md:58–72, positions](../../research/existing-solutions/polardb.md#1-from-wal-to-a-consensus-entry).

## 2. Failure and restart rules

**Finding.** BiHA documentation distinguishes a stalled worker from lost quorum contact. A watchdog can detect a local stall without proving leadership. PostgreSQL startup can skip redo after clean shutdown. Neither a heartbeat nor a redo callback is sufficient to admit clients.

**Proposed replay rule for both placements.** Crash recovery can read unconfirmed WAL directly from `pg_wal`, bypassing the adapter. Before applying each record from any source, PostgreSQL must verify that it belongs to the selected history. If the record ends beyond the permitted prefix, wait for a decision. Neither process placement enforces this check by itself.

**Other proposed checks for both placements:**

1. **Start and restart.** Keep SQL writes and fresh reads closed. Validate cluster and node identity, membership, durable term and vote, snapshot and contiguous log history before voting. Persist a new term and vote before replying. Never restore another voter's identity from a database backup.
2. **Loss of PostgreSQL.** A surviving daemon may vote only if it can still verify the required state and enforce exclusive ownership. A detached volume or uncertain history blocks voting. Recheck the local database against the selected history before replay or service. Repair divergent pages before reuse.
3. **Loss of Raft.** On process death, stall, broken local connection or lost authority, block publication and fresh reads in existing sessions too. Wake waiters with an uncertain outcome if commitment cannot be determined. Do not equate a timeout with rollback.
4. **Promotion.** Confirm the former writer is fenced before promotion. Verify the replay boundary, bind the new term to the timeline fork and replicate the term marker while ordinary writes remain closed. Require quorum commitment and recheck authority before admitting clients.
5. **Shutdown and updates.** Stop admission first. Transfer leadership if possible. Resolve outstanding requests or record uncertain outcomes. Persist state before releasing storage. During rolling maintenance, check voter availability, wire and disk formats, and local adapter compatibility before each restart. Refuse an incompatible pairing.

**Sources:** [biha.md:171–180, stalled worker](../../research/existing-solutions/biha.md#a-stalled-worker-is-a-different-failure), [extension-feasibility.md:76–82, vote and snapshot](../extension-feasibility.md#3-persistent-state-and-wal-recycling), [extension-feasibility.md:154–181, restart and promotion](../extension-feasibility.md#5-replay-promotion-and-rejoin), [extension-feasibility.md:197–210, core enforcement](../extension-feasibility.md#6-implementation-choice).

## 3. Tests that could change the choice

**Hypotheses and proposed tests. None ran for this draft.** Hold the workload, quorum, storage policy and durability requirements constant.

- **Copies and scheduling.** A worker might avoid a socket copy. A daemon might achieve the same result with retained ranges. Measure bytes copied and written per WAL byte, CPU, context switches, throughput and p99 commit latency.
- **One loop or split I/O.** Compare one event loop with a single Raft state owner and separate disk or network workers. Delay disk flushes and stall one peer. Measure heartbeat delay, false elections and queue growth. Reorder completions and reject any premature durable reply.
- **Failure isolation.** Kill or pause each process separately. Partition a live leader. Restart after a vote, a partial write and a fork before marker commitment. Reject double votes, concurrent writers, lost acknowledged rows or replay beyond the permitted prefix.
- **Operations.** Repeat installation, container replacement, PostgreSQL restart and a rolling update. Measure manual steps, unavailable voters and time to the first verified SQL write. Test a stale volume and an incompatible adapter. Neither should silently rejoin.

Compare operational cost and latency only for variants that pass the [safety checks](#2-failure-and-restart-rules). Process count alone does not measure maintenance effort.

**Sources:** [project-principles.md:21–33, evaluation criteria](../../project-principles.md#2-second-priority-performance-and-efficiency), [biha.md:178–180, isolation test](../../research/existing-solutions/biha.md#a-stalled-worker-is-a-different-failure), [extension-feasibility.md:177–181, interrupted promotion](../extension-feasibility.md#5-replay-promotion-and-rejoin).
