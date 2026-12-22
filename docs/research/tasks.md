# Research tasks

**Status:** a working statement of research tasks from the discussion; the questions and expected outputs do not imply that the research has already been completed.

[Русская версия](tasks.ru.md) · [Agreed principles, priorities and architectural choices](../project-principles.md)

## 1. Build prioritized inventories and an architectural survey of existing Raft solutions

**Task:** discover, classify and prioritize existing third-party Raft implementations for PostgreSQL and other database systems with WAL-like logs. Study their architectures in order of research value and establish the specific mechanisms connecting consensus to database logging, execution and recovery.

**Status:** already in progress. The PostgreSQL inventory, study priorities and architectural dossiers are available; deeper analysis of individual solutions continues. Other database systems form a separate research direction; the PostgreSQL materials do not establish completion of the entire survey.

### Scope and approach

1. **Inventories for two directions:** PostgreSQL and other databases/systems with WAL-like logs. Include open-source and commercial solutions, prototypes and archived projects, recording maturity, source availability and project status. Label architectural analogues using other consensus protocols separately.
2. **Study priorities:** rank by value for pgiraffe's design, relevance to the key questions and the ability to verify mechanisms. Treat implementation language and project activity as planning attributes; research priority is not a product deployment recommendation.
3. **Architectural dossiers:** use source code or, where unavailable, public technical material to examine components, the data path, the object of consensus, Raft log design and its relationship to WAL. For PostgreSQL, identify core integration methods, required patches and reused native mechanisms.
4. **Shared analysis framework:** answer the [key questions](existing-solutions/postgresql/analysis-questions.md): alignment of log head / Raft commit / apply boundaries with PG replay; client behavior during failover; initial state transfer; safe membership changes; custom or built-in PG replication and their combination. Examine the related election, durable acknowledgement and divergent-history recovery mechanisms.

Check mechanisms against the Raft model and guarantees; distinguish verified implementation from claims, hypotheses and gaps. Record the version or commit and evidence links. Closed source limits the depth of conclusions but does not exclude a solution from the inventory.

**Output:** two prioritized inventories, individual architectural dossiers and a comparative survey of database/consensus integration approaches: which mechanisms could be used in pgiraffe, which PostgreSQL changes they require and which questions remain open.

Current materials: [PostgreSQL inventory](existing-solutions/postgresql/README.md), [study priorities](existing-solutions/postgresql/study-priorities.md), [architecture comparison](existing-solutions/postgresql/architecture-comparison.md), [integration classification](existing-solutions/postgresql/integration-classification.md), [dirac/pg-raft](existing-solutions/postgresql/dirac-pg-raft/README.md), [other database systems](existing-solutions/other-databases/README.md).

## 2. Study the user journey in an existing PostgreSQL HA stack

**Task:** build an architectural model and a map of user scenarios for PostgreSQL managed by Patroni with etcd and client access through Odyssey or PgBouncer. Compare this cluster's behavior with a direct connection to a single PostgreSQL server and identify the difficulties pgiraffe should eliminate.

**Materials:** [components and architecture variants](postgresql-ha/architecture-overview.md) — the five products' roles, dependencies, possible compositions, connection diagrams and current research boundaries.

**User scenarios:** a [configuration registry and dossiers](postgresql-ha/user-experience/README.md) now cover 18 concrete topologies and 36 scenario classes, with a [coverage matrix](postgresql-ha/user-experience/coverage-matrix.md) and [comparison / PGiraffe requirements](postgresql-ha/user-experience/comparison.md). This is static analysis of pinned revisions; open questions and unverified composition compatibility are explicit. No experiments were performed; the corpus does not complete every direction of task 2.

### Model clarification

This is an HA stack with Raft in the etcd coordination store. Using etcd does not mean PostgreSQL WAL is replicated through Raft: Patroni uses built-in PostgreSQL streaming replication. [Patroni replication modes](https://patroni.github.io/latest/replication_modes.html), [etcd purpose and Raft](https://github.com/etcd-io/etcd).

| Component | Responsibility |
| --- | --- |
| PostgreSQL | SQL execution, transactions, data storage, WAL generation and replay; built-in replication between PG nodes |
| Patroni | Managing local PostgreSQL and coordinating roles, failover and switchover using a DCS |
| etcd | Consistent storage of control keys and metadata for Patroni coordination; its Raft applies to etcd data |
| Odyssey | Connection pooling and client-access routing; behavior depends on the version and configuration |
| PgBouncer | Connection pooling; the pooling mode determines how a client connection is bound to a server session |

Pooler roles: [Odyssey](https://github.com/yandex/odyssey), [PgBouncer and pooling compatibility](https://www.pgbouncer.org/features.html).

Treat Odyssey and PgBouncer as separate client-layer options. Do not assume both are deployed or placed in a particular sequence without a specific topology. For every configuration studied, record versions, topology, pooling mode, replication settings and how the new primary is discovered.

### What to trace

1. **Connection:** endpoint, driver, TLS and authentication, PG node selection, waiting for a free connection.
2. **Normal operation:** SQL execution, transaction boundaries, COMMIT and client acknowledgement; read/write routing where configured.
3. **Session state:** session parameters, prepared statements, temporary tables, cursors, LISTEN/NOTIFY and advisory locks; verify compatibility for the specific pooling mode.
4. **Role transition:** primary failure or planned switchover → role-change detection → route update → existing connections and open transactions → application recovery.
5. **Errors and retries:** driver errors and SQLSTATE, timeouts, lost COMMIT responses, determining operation outcomes, responsibility for reconnection and safe retries.
6. **Client-layer and coordination-layer failures:** pooler, etcd or network-path unavailability; what users observe and what the application must do.

Distinguish the client-to-pooler connection from the pooler-to-PostgreSQL connection: keeping the former alive does not by itself establish server-session or transaction continuity.

**Working hypothesis from the discussion:** the user experience of the configuration under study with Odyssey differs from that of a single PostgreSQL server and requires additional application actions. Identify and reproduce specific differences; Odyssey's presence alone does not establish incompatibility.

**Research output:** a component diagram with separate control and data connections; normal-operation and failure sequences; a table mapping “scenario → single-PG behavior → HA-stack behavior → application action → pgiraffe requirement”. For each finding, record the configuration and evidence: documentation, source code or experiment.

Also compare the administrator's journey: which components must be deployed, configured, connected and maintained to obtain a working cluster.

Study this stack as an existing system for comparison of user experience and operational simplicity; the [constraint in §4](../project-principles.md) still applies to pgiraffe's own architecture.

## 3. Study Amazon RDS and Aurora: compute/storage separation

**Task:** alongside other existing solutions, study Amazon RDS for PostgreSQL and Amazon Aurora PostgreSQL: separation of compute from persistent storage, WAL delivery and commitment, compute-node failover, and protection against competing writers.

Amazon RDS is a managed relational database service. RDS for PostgreSQL and Aurora PostgreSQL have different storage architectures; do not combine them into one model. [AWS comparison](https://aws.amazon.com/blogs/database/is-amazon-rds-for-postgresql-or-amazon-aurora-postgresql-a-better-choice-for-me/).

| Meeting-note term | Research clarification |
| --- | --- |
| **Stateless database principle** | Investigate persistent data being independent of a compute node. This does not mean the absence of session, transaction or cache state in memory |
| **Shared disk architecture** | Aurora uses a shared distributed storage layer: DB instances access one logical cluster volume, which is itself replicated |
| **“On top of a block device”** | RDS for PostgreSQL uses EBS block storage. Aurora uses a specialized distributed storage layer; do not automatically describe it as ordinary PostgreSQL on a shared EBS volume |
| **Disk reservation / storage fencing** | Investigate control over write access to shared storage. Reservations, particularly NVMe reservations in EBS Multi-Attach, are a possible interpretation of the note; their use by a specific RDS or Aurora configuration has not been established |

Evidence: [Aurora's shared volume and data independence from DB instances](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.StorageReliability.html), [EBS NVMe reservations](https://docs.aws.amazon.com/ebs/latest/userguide/nvme-reservations.html).

Aurora PostgreSQL documentation describes sending WAL to Aurora storage and waiting for storage acknowledgement at COMMIT. Investigate how this relates to replication, recovery and writer transitions. [Aurora PostgreSQL WAL](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.Tuning.concepts.html).

**Research output:** a separate diagram for each variant showing compute/storage boundaries, the WAL path, COMMIT acknowledgement conditions and the mechanism for fencing the former writer. Establish where replication and agreement occur, their guarantees, and implications for the client experience. Do not assume Raft is used.

This is a research direction for existing architectures, not a decision to use shared storage in pgiraffe.
