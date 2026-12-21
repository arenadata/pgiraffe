# Masahiko Sawada's pg_raft: administration experience

English | [Русский](admin-experience.ru.md)

[Dossier](README.md) · [User experience](user-experience.md) · [Experiments](experiments.md)

The deployment uses a PostgreSQL server and one preloaded extension per participating instance. The operator [provisions the servers and peers](#1-setup), [checks worker and database state separately](#2-operation-and-diagnosis), and manages [recovery outside this prototype](#3-recovery-and-maintenance).

## 1. Setup

Use the [PGXS build described by the author](project-overview.md#1-build-scope). On each writable server, install the extension and libpq with the build/runtime dependencies for that PostgreSQL installation. Add `pg_raft` to `shared_preload_libraries`, set `pg_raft.database` to the intended database (`postgres` by default), and start PostgreSQL. Create the extension in that database and call `pgraft.create_node(name, conninfo)`. PostgreSQL authentication and connectivity must allow each required peer RPC connection.

For a prototype group, use the [local group and peer functions](architecture-analysis.md#4-live-membership) to set the same group ID and corresponding peer records everywhere. Record actual node IDs: the [creation path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/pg_raft.c#L459-L491) derives the local ID from the creating backend PID and requests a dynamic worker. It is an inference that two hosts can generate the same ID; global allocation is not established. The [author lists the ID question as open](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L47-L48).

**Sources:** [Documented install and configuration](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/README.md#L7-L27); creation and group paths above.

## 2. Operation and diagnosis

- Check the worker startup and role messages. The [worker exits if no local node exists](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L1082-L1112). A server that stays in physical recovery does not start it.
- Compare `pgraft.node` and `pgraft.node_group` across servers. Check node IDs, group IDs and peer connectivity before interpreting the local voter count.
- Compare worker term, vote and index logs with `pgraft.node_state`, `pgraft._log_entry_raw` and `pgraft.log_entry`. The [worker dump](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L73-L103) labels in-memory state. The view and RPC success do not prove durable replication.
- Treat connection strings as sensitive in log collection. The [peer reload path](https://github.com/MasahikoSawada/pg_raft/blob/320d2cb89a5a971ed2b3f9430b16a5ed20344da1/worker.c#L193-L221) includes connection strings in log messages.

**Sources:** Startup, log and reload links above; [extension schema and state](architecture-overview.md#2-state-and-boundaries).

## 3. Recovery and maintenance

After restart, inspect the persisted vote and the reconstructed log state. Restart can restore the PostgreSQL instance and its local tables. The extension does not thereby re-create a lost peer, append missing entries, or reconcile different database histories. No verified rolling upgrade, online membership, promotion or restore procedure exists for this prototype. Do not copy one node's voter identity as a recovery method.

The deployable pieces are few, but the operator still configures each PostgreSQL server and its peer records. Data safety and service recovery remain separate administrative work. The [pgiraffe administration goal](../../../../project-principles.md#3-another-significant-priority-simple-deployment-and-administration) requires an integrated recovery procedure in addition to compact packaging.

**Sources:** [Local startup and missing catch-up](architecture-analysis.md#3-initial-state-and-catch-up); [membership](architecture-analysis.md#4-live-membership); [prior repair boundary](../../masahiko-sawada-pg-raft.md#physical-failover-test).
