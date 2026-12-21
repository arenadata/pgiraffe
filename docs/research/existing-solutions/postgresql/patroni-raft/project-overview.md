# Patroni: project and research scope

English | [Русский](project-overview.ru.md)

Patroni manages PostgreSQL availability through a distributed configuration store (DCS). This dossier examines its [optional built-in Raft DCS](#1-scope-and-source). The general Patroni design remains an [external HA baseline](#2-comparison-baselines). See the [architecture overview](architecture-overview.md) and [six answers](analysis-brief.md).

## 1. Scope and source

**Verified source.** The `raft` adapter uses Python and PySyncObj. It opens a control journal and snapshot per voting address. `patroni_raft_controller` runs the same key-value store without managing PostgreSQL. The [adapter construction](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/dcs/raft.py#L135-L168) and [controller constructor and loop](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/patroni/raft_controller.py#L11-L27) establish this distinction.

**Project documentation.** At the reviewed [Patroni revision](https://github.com/patroni/patroni/tree/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab), the [Raft backend is deprecated](https://github.com/patroni/patroni/blob/b6d00ee4d6740bdb89f6dfd96b0d70a5268b6cab/docs/yaml_configuration.rst#L205-L219). The label applies to this DCS. It does not describe the maturity of general Patroni or imply a removal date. The [original study](../../patroni.md#1-decision) examines general HA paths with stock PostgreSQL and an external controller. The [etcd user-journey baseline](../../../tasks.md#2-study-the-user-journey-in-an-existing-postgresql-ha-stack) is a separate configuration. Its etcd Raft entries also contain control state; its DCS implementation and operational requirements differ.

**Evidence limits.** The [dependency analysis](architecture-analysis.md#dependency-is-a-real-evidence-boundary) covers a permitted PySyncObj floor, not the distribution or compatibility of deployed versions. [Prior results and test limits](experiments.md#1-prior-executed-results) distinguish a library harness and unit tests from a running PostgreSQL cluster.

**Sources:** pinned adapter, controller and YAML documentation above; [original Patroni study](../../patroni.md).

## 2. Comparison baselines

- **BiHA:** [vendor-documented integrated HA and native WAL](../../biha.md#2-extension-and-core). Compare its [three thresholds](../../biha.md#3-three-different-thresholds) with Patroni's lease, native sync wait and promotion eligibility. The BiHA study does not verify its internal ACK or restart paths from source.
- **Neon safekeepers:** [Paxos-derived WAL consensus](../../neon.md#1-wal-and-durability). Safekeepers hold the data history and report quorum progress; [SQL and pageserver progress](../../neon.md#2-sql-and-page-server-progress) remain distinct. A Patroni voter can hold only metadata.
- **Open PolarDB X-Paxos:** [WAL plus consensus descriptors](../../polardb.md#1-from-wal-to-a-consensus-entry) and [physical flush before ACK](../../polardb.md#2-from-follower-disk-to-committed-wal). Its [core visibility paths](../../polardb.md#3-sql-visibility-and-page-writes) differ from Patroni's external policy. The open implementation is separate from closed Parallel-RAFT.

**Inference for pgiraffe.** Patroni is a reference for [authority and policy transitions](design-takeaways.md#1-reuse). Native inter-node streaming conflicts with the [agreed replication constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft).

**Sources:** the three comparison studies and project principles above.
