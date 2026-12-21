# pgElephant/pgraft: Admin experience

English | [Русский](admin-experience.ru.md)

[Dossier](README.md) · [Components](project-overview.md#1-programs) · [Recovery mechanism](architecture-analysis.md#3-initial-state-and-catch-up)

Each member needs a running PostgreSQL instance, the C extension and its Go library. pgraft does not require an etcd service. Operators still provision PostgreSQL nodes, configure peer identity and durable storage, and own any native SQL HA layer.

## 1. Set up and change membership

Install the matching extension build on each member. For source builds the [upstream instructions](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L59-L80) list PostgreSQL 15+, Go 1.23+, json-c and pkg-config. Set `shared_preload_libraries`, unique member names, the same ordered initial membership and cluster token, local peer bind and advertise addresses, and separate durable `pgraft.data_dir` directories. Restart PostgreSQL and create the extension in the database used for its SQL API. See the [configuration instructions](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L122-L158) and [initial health checks](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L160-L187).

Operate the peer listener on the intended private network. Upstream [documents that peer traffic is not encrypted](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L93-L105). For a new node, provision PostgreSQL first, configure `existing` mode, and submit one change through the current leader. Preserve the member-name order used to assign IDs. Check current membership after each change. See [membership timing and lost replies](architecture-analysis.md#4-live-membership).

## 2. Diagnose and recover

- Compare `get_cluster_status`, `get_nodes`, `log_get_replication_status`, and `log_get_stats` on reachable nodes. Use [the status API](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/README.md#L219-L239), server logs, and known KV values. Membership and high Go apply progress do not prove local KV visibility.
- On a worker failure, inspect `pgraft:` messages. The [operator guide](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L84-L91) documents the worker restart delay. Investigate disk writes and C retries separately. At `835bf392`, wait for a retryable write fault to clear; after Raft fsync failure, recovery requires restart and replay.
- If a node loses or rolls back its Raft storage, keep it out of service. The [operator guide](https://github.com/pgElephant/pgraft/blob/835bf392357d0c3f16633d4323ffac78800d8023/docs/operations/limits.md#L39-L52) calls for removal and re-addition. This needs a working old majority. Do not copy another member's identity through a PostgreSQL backup.
- For a restart with intact storage, check voter configuration and KV state separately. The [revision differences](architecture-analysis.md#3-initial-state-and-catch-up) include one-time JSON migration and snapshot payload changes. Mixed-version rolling upgrades, incomplete images, paused restore, and physical PostgreSQL rejoin have no demonstrated procedure in this study.

The operator must still install and configure PostgreSQL per node, distribute matching extension builds, assign identities, manage peer storage, and intervene after storage loss. No deployment time or recovery effort was measured. For standard SQL, independent PostgreSQL HA adds another lifecycle.
