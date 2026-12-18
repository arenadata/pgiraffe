# Agreed product principles, priorities and architectural choices

**Status:** a working record of agreed goals and architectural constraints from the discussion. Further feedback will be added. Research ideas are marked separately; this document does not describe guarantees already implemented.

[Русская версия](project-principles.ru.md) · [Research tasks](research/tasks.md)

## 1. Highest priority: the end-user experience

Design the system around the needs of application end users. This priority focuses on users' interaction with the system; administrative convenience is considered separately.

The goal is to make working with PostgreSQL + Raft more convenient and predictable than with existing comparable solutions.

### The cluster should behave like one PostgreSQL server

To the client, the cluster should look and behave like a single logical PostgreSQL server. Its distributed nature should remain an internal implementation detail wherever possible.

The system should handle leader discovery, routing and failover wherever possible. Unavoidable errors and uncertain operation outcomes should have understandable behavior and clearly documented guarantees.

Specific requirements for compatibility, connections, sessions and transactions remain to be defined.

## 2. Second priority: performance and efficiency

Optimize latency, throughput and resource consumption within the chosen user-facing guarantees. Evaluate performance alongside the experience users receive.

**Design order: user scenario and its guarantees → architecture → optimization.**

## 3. Another significant priority: simple deployment and administration

pgiraffe's advantages should include compact packaging, simple configuration and straightforward cluster maintenance. Aim to reduce the number of separately installed and configured components, external dependencies and manual steps needed to start, upgrade and recover the system.

**Desired experience:** deploy and configure an integrated solution instead of assembling and coordinating a large stack of separate products. A single deployable component is an example of the intended simplification; the actual packaging remains undefined. This concerns independently managed components, not a single node or a single process.

Assess simplicity through the number of required components, settings and administrative steps, time to a working cluster, and the complexity of upgrades and recovery.

## 4. Architectural constraint: implement replication through Raft

**Meeting outcome: do not use built-in PostgreSQL replication in the proposed cluster, whether synchronous or asynchronous.** The cluster must not use a PostgreSQL primary/standby architecture with built-in replication between those servers.

Raft modules must implement inter-node log replication and consensus. Their structure, placement and PostgreSQL integration interfaces remain undefined. Raft leader/follower roles remain roles of the consensus protocol.

The motivation for this constraint is to design replication around performance and efficiency requirements. Expected benefits require validation through measurements.

**Research idea:** investigate extending the PostgreSQL WAL writer process as a possible integration point. This is not a selected architecture.

Determine separately which local PostgreSQL mechanisms for WAL generation, storage and application can be reused and how to connect them to the Raft commit barrier.
