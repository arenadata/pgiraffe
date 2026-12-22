# Key questions for Raft implementations for PostgreSQL

English | [Русский](analysis-questions.ru.md)

A shared framework for architectural analysis of existing solutions. For each project, establish **the concrete mechanism addressing each question and the guarantees that mechanism provides**.

## 1. How are the Raft log and PostgreSQL WAL models reconciled?

What does Raft agree on, and how do its **Received / Log Head → Raft Commit Barrier → Raft Apply Barrier** boundaries relate to PostgreSQL's progress? Where is the commit barrier implemented, and which primary/standby actions does it constrain: WAL delivery and replay, flush completion or COMMIT? What happens to an uncommitted suffix that has already affected PG state?

Boundary names in this model and their corresponding Raft positions:

| Term | Position | Meaning |
| --- | --- | --- |
| **Received / Log Head** | `lastLogIndex` | End of the local Raft log: entries have been received or created by the leader and appended to the log |
| **Raft Commit Barrier** | `commitIndex` | The node's known committed-prefix boundary, through which apply is permitted |
| **Raft Apply Barrier** | `lastApplied` | Boundary of the prefix applied to this node's state machine |

The two points “received / replayed” are a simplified standby model; PostgreSQL also has write and flush positions. The central difference is **the absence of a built-in boundary for Raft commitment of WAL**. Establish separately what Raft apply means in each solution and how it relates to PG replay.

![Three log models: Raft with Received / Log Head, Raft Commit Barrier and Raft Apply Barrier; PostgreSQL physical standby; PostgreSQL primary](diagrams/raft-wal-frontiers.png)

Numbers are illustrative: Raft indexes and WAL LSNs are different coordinates; equal diagram lengths do not imply a one-to-one mapping between entries.

**HTML version:** [the Raft log, physical standby and PostgreSQL primary](raft-wal-frontiers.html#en). Standalone HTML to open in a browser: RU/EN switching, boundary explanations and an example of their integration in Dirac.

## 2. How is client operation handled when the primary changes?

How does a client find the primary, who detects its replacement, and who reconnects? What happens to an existing connection, an open transaction and session state? How is an unknown COMMIT outcome after a lost reply handled, and how can an operation be retried safely?

## 3. How does a new node obtain initial state and catch up?

Where do the data come from, and how are they transferred to an empty node? How is the initial copy aligned with the log, from which position does recovery continue, and how is a gap-free transition to the cluster's current history ensured?

## 4. How is live cluster membership changed safely?

Does the solution support adding and removing members without stopping the cluster? When does a node gain or lose voting rights, how does the quorum change, and what happens on failure midway through the transition, removal of an unavailable member or removal of the current leader?

**“The node has received the data” does not yet mean “the node is a quorum member.”** Initial state transfer and changes to voting membership are separate tasks whose relationship must be established.

## 5. Who implements replication, and is built-in PostgreSQL replication used?

How are the log or changes transferred between nodes: built-in PostgreSQL replication, a custom transport implemented by Raft modules, or a combination?

- **Built-in PG replication:** whether it is used; if so, physical or logical, synchronous or asynchronous, on which part of the data path and with which acknowledgement conditions.
- **Custom replication:** which component transfers data, what it transfers, and how delivery relates to acknowledgements and Raft commitment. Explicitly identify cases where Raft agrees only on control state.
- **Hybrid design:** describe inter-node transport separately from local delivery into PostgreSQL. Using the PG protocol locally does not imply that inter-node replication is also built-in.

Establish separately whether PG's synchronous replication wait mechanism is reused: log transport and COMMIT waiting are distinct parts of the integration. Answer for each operating mode, identifying the components involved.

## 6. What exactly is stored and replicated in the Raft log?

What does the agreed log contain: SQL statements or transactions, logical row changes, physical WAL records, WAL byte ranges, pages/blocks, or control metadata?

- **Log unit:** what one Raft entry contains and what it corresponds to in PostgreSQL. Check granularity explicitly: a Raft entry may contain several operations or part of a WAL record; do not assume one entry equals one SQL statement or WAL record.
- **Creation and application:** who produces the entry's contents and what applying it means — executing SQL, applying logical changes, materializing WAL bytes, or physical redo. Distinguish application in the Raft state machine from subsequent replay in PostgreSQL.
- **Consensus scope:** does Raft agree on the database changes themselves, or only cluster control state — PostgreSQL primary assignment, configuration and other metadata? If data are transferred separately, explain how that stream relates to the Raft log.

## 7. How does a user set up, adopt and verify PostgreSQL replication?

Examine two scenarios:

- **A. New system.** The user starts with a clean environment.
- **B. Migration.** The user migrates from a PostgreSQL instance that contains data and serves applications without replication.

Examine each scenario from two perspectives.

### 7.1. Administrator experience

- **A. Bare machines:** which hosts, network connections and storage does the system require? Which services run on each host?
- **B. Stock PostgreSQL with data and no replication:** does the target accept the existing data format and directory? If not, how does the operator copy or convert the data? How does the operator check existing data and replica catch-up, isolate the old writer and switch clients? How long must writes or service stop? When is rollback still safe, and how can the operator preserve later writes?

For each path, what is the exact sequence of commands and settings on each host, from installation to replica readiness? How does a client connect and commit a unique row in an ordinary table? How can the user verify that row on a replica or through independent recovery? Which steps lack evidence? Which can users reuse as is, simplify or automate?

### 7.2. Application developer experience

How does a developer build a new application or adapt an existing application to use replicated PostgreSQL?

- **Connections and dependencies.** Which drivers, libraries and additional components are necessary? Does the system support standard PostgreSQL drivers, ORMs and connection pools? Must the developer change the connection string?
- **Application changes.** Must the developer change source code, SQL queries, the data schema, transaction management or error handling? Must the application know the cluster topology, node roles or consensus protocol?
- **Behavioral compatibility.** Does the system preserve standard PostgreSQL semantics for transactions, isolation levels, read-after-write consistency, prepared statements and session state? Which additional guarantees or limitations apply?
- **Failure handling.** Which errors does the application receive when the leader changes or the cluster loses quorum? Who reconnects and retries operations? Who determines the transaction outcome if the application receives no reply to COMMIT?
- **Deployment constraints.** Where can the application and database nodes run? Does the system require a shared file system, shared memory, special privileges or network settings? Can nodes run in separate Docker containers, virtual machines, Kubernetes pods and on different physical servers?
- **Development and testing.** How does the developer set up an environment for local development and CI? Can developers use stock PostgreSQL for development and testing? Which differences require separate tests on a replicated cluster?

Use the same warehouse management application in every dossier for both scenarios. The application must create an order, reserve inventory and read the updated stock level.

For each scenario, give a minimal working example of how the application interacts with the database. For migration, show the configuration and source code **before and after** the change. Identify required, recommended and unnecessary changes.

Which steps can the system eliminate, automate or hide from the developer without changing its guarantees?

For each answer, record the mechanism, native PostgreSQL facilities used, code or documentation evidence, and proof boundaries. Explicitly identify missing implementations or unavailable information.

Related material: [PG integration classification](integration-classification.md), [detailed root problems](integration-problems.md), [solutions inventory](README.md).
