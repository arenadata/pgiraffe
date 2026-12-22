# Deployment and administration experience

English | [Русский](admin-experience.ru.md)

**Purpose.** Reconstruct the dirac/pg-raft administrator's path: installation → configuration → bootstrap → operation → maintenance → recovery → upgrades. Assess it against [PGiraffe's product principles, §3](../../../../project-principles.md).

**Brief.** Dirac combines Raft, WAL capture, local PostgreSQL supervision and backup in one `pg_raft_node` per server. The administrator prepares PostgreSQL and Dirac, agrees on a static node configuration, supplies a shared filesystem backup store, runs `pg_raft_initdb` once, then starts the nodes and a separate `pg_raft_proxy`. Initial restore, promotion, return to standby and periodic backups are automated; distribution, proxy/store availability, interface security, membership changes and upgrades lack a unified operational mechanism.

**Status and evidence.** Source review through 2026-12-22; saved checks retain their recorded dates and configurations; revision [`c7e4fd01ad32cf56181e77d43352d74adfb33aef`](https://github.com/dirac/pg-raft/tree/c7e4fd01ad32cf56181e77d43352d74adfb33aef), pristine source checkout. The text distinguishes source-derived mechanisms, experimental observations and unverified procedures. It describes an experimental project, not a validated production runbook. The full SQL/client path is in [user-experience](user-experience.md); the four modes are detailed in [commit-barrier-analysis](commit-barrier-analysis.md).

## 1. What must be installed and maintained

| Component / dependency | Where and when needed | Administrator's responsibility / evidence |
| --- | --- | --- |
| PostgreSQL and its utilities | Every node; a separate temporary PG during bootstrap | Prepare `install_dir/<major>/bin`: `postgres`, `initdb`, `pg_basebackup`, verification tools and `pg_controldata`; Dirac starts PG itself. [Paths][init], [processes][pg] |
| `pg_raft_node` | One daemon per PG; PG creates its own backend/background processes | Raft, capture, a local replication server, supervision and backup are embedded in the daemon; this path needs no separate etcd/Patroni. [Node][node-start] |
| `pg_raft_initdb` | Once per new cluster | Creates the initial database and first backup; it is not a permanent service. [Bootstrap][init] |
| `pg_raft_proxy` | A separate process providing a single client endpoint | Install, start and monitor separately; the distribution does not provide automatic HA of the proxy itself or a single highly available address. [Proxy][proxy-start], [documentation][proxy-doc] |
| `DirBackupStore` | One shared directory **per cluster**, accessible to every node | On separate hosts, supply a shared filesystem, permissions, capacity, availability and correct rename/fsync/mtime semantics. This is external storage, not built-in directory replication or S3. [Store][store], [backup][backup] |
| FUSE 2 | With `wal_capture="fuse"` | Linux: libfuse 2, usable `/dev/fuse`, permitted mount/unmount through `fusermount`; macOS: macFUSE. PG and the mount must be accessible to the service user. The daemon mounts it. [FUSE][fuse] |
| PG patch + `pg_raft_wal` | With `wal_capture="hook"` | Build PG with the added hooks and the module; Node sets preload and the Unix socket. This is integration class 3, not an extension for an arbitrary stock PG. [Build][hook-build], [configuration][node-config] |
| Build tools and runtime libraries | Source builds; shared libraries are also needed at runtime | C++23, Boost.Build, Boost, toml11, cxxopts, OpenSSL; scripts also build LZ4/PG. The current build links libfuse and the Linux proxy links liburing, even when another capture/relay mode is selected. Restore calls `/usr/bin/rsync`. [Build][build], [proxy build][proxy-build], [restore][pg-restore] |

**Distribution and versions.** The checkout supplies `b2` builds and dependency scripts; no package-install, container-deployment or production service manifests were found there. Supported prebuilt packages/images outside the checkout have not been established. The upstream root README claims macOS/clang 17/macFUSE and Linux/gcc 14/libfuse 2, but contains stale PG17 and LMDB information. Current `Config` and scripts select PG18/18.7 and use a custom ledger. Lack of a server-core patch in FUSE does not establish compatibility with “all PostgreSQL versions”. The regular PG build script separately changes the libpq Makefile. [README][upstream], [config][config], [installer][installer], [ledger][ledger-doc]

`external/install.sh` clears `/opt/pg_raft/*` and `external/BUILDS`: it is not a harmless update of an existing installation. PG itself does not need root; the administrator first provides writable install/data/store/socket directories to an ordinary service user and arranges FUSE permissions. The distribution does not create a general systemd/container setup, log collection or boot-time startup. [Installer][installer], [FUSE][fuse]

**Our research environment is a separate case.** It used Ubuntu/GCC13, cache-local dependencies, adjusted paths and removal of `-Werror` for a PCH diagnostic; PG18.7 and the module were built separately. Dirac implementation files were not changed. All four smoke modes used the same patched PG binary, with hooks inactive in FUSE; this was not a separate stock-PG-distribution test. Details and hashes: [build and checks](experiments/commit-barrier/README.md), [evidence-summary](experiments/commit-barrier/evidence-summary.json).

## 2. From empty hosts to the first connection

1. **Every host:** install matching PG/Dirac binaries and runtime dependencies; assign directory ownership and access to the store. For FUSE, check device/mount permissions; for hooks, match the patched PG and module exactly.
2. **Cluster-wide:** prepare consistent TOML. `[[server]]` is an ordered list; IDs are zero-based indexes. The list and ID mapping must agree across nodes and proxy; local `dir` may refer to local storage. Reserve PG/HA ports, the entire proxy-port range and a short `socket_dir`. Choose capture/wait and the ledger-sync contract **before** startup. [Parser][parser], [config][config]
3. **Once, before any Node:** run `pg_raft_initdb --config <config.toml> [--port <bootstrap-port>]`. It creates scratch PGDATA, runs `initdb --data-checksums`, applies PG/HBA settings, starts a temporary primary, takes `pg_basebackup -X stream`, verifies and publishes the backup, then stops the temporary PG. It defaults to the first server's PG port. A nonempty store is rejected: use a separate store per cluster. [CLI][init-cli], [implementation][init], [PG init][pg]
4. **Each node, at service startup:** `pg_raft_node --config <config.toml> --id <N>`. Node opens local Raft state; if PGDATA is absent, it restores the latest backup, attaches capture and the local sender, then starts PG as a standby. The elected leader separately catches up PG and promotes it. **`Node … started … as a standby` does not mean the primary is ready.** [Start][node-start], [promotion][promote]
5. **Proxy host:** `pg_raft_proxy --config <config.toml>`; check `/primary`, `/status.json` and SQL through the main endpoint. `/primary` should identify the selected serving node; SQL should report `pg_is_in_recovery() = false`. Check the application and other nodes' replay, not just an open TCP port. [CLI][proxy-cli], [HTTP][http]

```text
curl http://<proxy-host>:<http-port>/primary
curl http://<proxy-host>:<http-port>/status.json
psql "host=<proxy-host> port=<proxy-port> dbname=postgres user=<sql-role>" \
  -c 'SELECT pg_is_in_recovery();'
```

These CLI/API forms are verified, not a complete security configuration. Supply passwords through standard libpq mechanisms, not in this example.

**An existing database.** `pg_raft_initdb` has no option to adopt existing PGDATA or connect to a running PG: it always creates a fresh database. No supported physical import/adoption procedure was found in these CLI/code paths. Substituting an unrelated backup into the store is not an established migration method. Loading SQL into a newly created cluster would be a separate PG migration, not tested here. [Init][init], [CLI][init-cli]

## 3. Configuration: what the operator must coordinate

| Setting | Default / application | Operational meaning |
| --- | --- | --- |
| `dir`, `install_dir`, `pg_major_version` | Empty `dir`; install `/opt/pg_raft/postgresql`, major `18` | Set an explicit working directory; binaries come from `<install>/<major>/bin`. Choosing a major does not perform an upgrade |
| `[[server]]`: `hostname`, `pg_port`, `ha_port` | Ordered static list | `hostname` is used for connections; Node binds its HA port to the IPv4 wildcard. Do not reorder IDs with retained state |
| `socket_dir` | `/tmp` | Short local path. Sender selects an available `.s.PGSQL.<port>` name starting at `pg_port+20000`; hooks use `.s.pg_raft.<pg_port>`. These are Unix sockets, not external TCP replication ports |
| `proxy_pg_port`, `proxy_http_port` | `5432`, `8080` | Main SQL port plus `N` fixed ports `base+1+i`; separate HTTP. CLI uses `0.0.0.0` from `ProxyOptions`; its arguments/TOML expose no listen-address setting |
| `wal_capture`, `commit_wait` | `fuse`, `fsync` | Two independent choices; four combinations below. Parser rejects invalid values |
| `leader_sync`, `follower_sync` | Both `false` | ACK normally does not wait for ledger fdatasync. Both `true` enable sync on the quorum-acknowledgment path; this is a prerequisite of the stricter mode studied here, not proof of every power-loss scenario |
| `pg_config`, `pg_hba` | Applied by `pg_raft_initdb` | Current Node does not reapply these TOML sections to an existing database. It rewrites role/capture `pg_raft.conf` on startup; other PG files need separate management |
| PG defaults | `fsync=on`, `synchronous_commit=on`, `wal_sync_method=fdatasync`, `wal_level=replica`, `wal_recycle=off`, `wal_init_zero=off` | Overrides are allowed; disabling/bypassing the expected flush/commit path can weaken guarantees. Support for one sync method does not establish support for all others |
| `backup_store` and three backup thresholds | Store required; `backup_interval_secs=21600`, `backup_wal_size=4294967296`, `backup_pending_timeout_secs=120` | Shared access and capacity; staggered deadlines and refreshed pending leases. These settings do not automatically delete old backups |
| `ledger_file_size`, `write_op_bytes`, `io_threads` | `1 GiB`, `64 KiB`, `2` | Extra storage/I/O and batching; ledger file size must be a power of two, >32 MiB and ≤2 GiB |
| Timers | `Options`: election base `200 ms`; `NodeOptions`: poll `500 ms`, promotion `60 s` per stage, backup check `60 s` | These are C++ API defaults, **not CLI TOML settings**. Proxy API: failover window `30 s`, upstream connect `5 s`; CLI additionally exposes engine/threads/spin-us |

Table evidence: [config][config], [parser][parser], [PG defaults/HBA][pg], [generated config][node-config], [Unix sender][sender-socket], [hook listener][hook-socket], [Raft options][raft-options], [Node options][node-options], [Proxy options][proxy-options], [CLI][proxy-cli]. Editing TOML is not reload: applications read it on startup and implement no Dirac reload handler. `PgInstance::reload()`/ordinary PG reload is a different mechanism. [Node CLI][node-cli], [PG reload][pg-reload]

| Capture + wait | How the primary waits for Raft | Additional operator responsibility |
| --- | --- | --- |
| FUSE + `fsync` | Captured WAL fsync waits for Raft commit | Preserve the explicit WAL-flush path through FUSE; our FUSE probe found that `O_SYNC/O_DSYNC` did not substitute for it |
| FUSE + `sync_rep` | fsync waits for local append; native PG SyncRep waits for synthetic `SyncAcker` | Preserve `synchronous_standby_names='pg_raft'` and suitable `synchronous_commit`; cancellation of native wait can release a local commit before quorum |
| Hooks + `fsync` | Custom flush hook waits for Raft commit | Patched PG and preload must match; this is not a FUSE mount |
| Hooks + `sync_rep` | Flush completes locally; custom commit hook waits for Raft | Cancel did not interrupt the commit hook in our probe, but PG calls it only under the relevant conditions; `local/off` can bypass it |

In all four modes, follower PG remains a native physical standby receiving agreed WAL from **local** Dirac sender. Inter-node delivery uses Raft. A synthetic `remote_apply` ACK does not confirm another PG's redo. Even in fsync mode, `synchronous_commit=off` permits an early response; changing `synchronous_standby_names` is critical for FUSE/sync_rep. Also, the `pg_config` parser accepts numbers/strings, not TOML booleans; values are emitted as PG configuration text, so PG quoting must be correct. These settings form the operational contract, not arbitrary safe tuning knobs. [Tracker][tracker], [settings and native callers](commit-barrier-analysis.md), [checks](experiments/commit-barrier/README.md)

**Layout support boundaries.** The main stack assumes 16 MiB WAL segments and 8 KiB WAL blocks. Managed bootstrap matches this; a different build/geometry is not covered by the general statement “unpatched PG”. External tablespaces require separate relocation: backup supplies no `-T`, store and restore preserve symlinks, and a PGDATA tree does not include arbitrary external trees. [Code and conditions](source-verification.md#compatibility).

### Access, roles and TLS

SQL roles and passwords are PG state, changed through SQL on the primary and carried with WAL. HBA, certificates and configuration files are not distributed by those SQL/WAL changes: initial files may be included in a physical backup, but ongoing changes/rotation must be provided on every node. Proxy passes the SQL/TLS stream to PG; for one client name, the selected PG's certificate must match that name. Our probe verified SCRAM and `verify-full` before/after handover only with a test role and temporary certificate. [PG config][pg], [user experience](user-experience.md), [TLS check](experiments/user-experience/README.md)

HBA is **appended** to the `initdb` file: user-supplied lines precede project defaults, but follow preexisting rules. The defaults list alone does not establish effective SCRAM for every connection. Built-in poll/backup/SyncAcker connections use local PG; HBA/password changes must preserve their operation. A significant constraint: built-in `PgClient` connects over loopback as `$USER` (fallback `postgres`) and rejects password challenges; `SyncAcker` uses the effective OS user name and likewise accepts only `AuthenticationOk`. Switching every local connection to SCRAM requires changing these clients. Bootstrap creates no separate application credentials; SQL roles must be prepared separately. No ready credential/certificate distribution mechanism was established in Node. [HBA][pg], [poll client][poll-auth], [acker][acker-auth], [backup tools][pg-backup]

HTTP is plain read-only GET without authentication: `/health`, `/primary`, `/status`, `.json`/`.html` variants. Raft's HA listener likewise has no established peer-identity authentication; server-handshake TLS is unimplemented. Local WAL sender replies `AuthenticationOk`; the hook socket accepts requests without a separate credential check in this path. Their access boundary is network placement, socket-directory permissions and umask supplied by the operator. CLI exposes no separate HTTP bind/auth setting; `proxy_http_port=0` means an OS-assigned port, **not disabling HTTP**. [HTTP][http], [bind][proxy-start], [Raft handshake][handshake], [local sender][sender-auth], [hook listener][hook-socket]

## 4. What the operator can observe

- **Proxy alive:** `/health` always returns `200 ok` after handling GET; it does not check PG, leader or quorum. **Route selected:** `/primary` returns `200` with server/hostname/port or `503`; tracker selects the unique node with HA leader+serving flags. This is the proxy's observation, not a new quorum round. During promotion, a failed `CHECKPOINT` only logs a warning and does not itself block `serving=true`: serving does not confirm success of every preparatory step. [Promotion][promote] [HTTP][http], [proxy tracker][leader-tracker]
- **Node state:** `/status.json` exposes connected/leader/serving, `applied_idx`, `primary_flushed_lsn`, `standby_applied_lsn`, errors and bridge counts. `applied_idx` means Raft apply/materialization, not PG redo. The API does not expose separate log head, commit index, every voter's match index or proof of a current quorum. Responses are collected sequentially with up to 2 s per node, not an atomic cluster snapshot. [Status][status], [wire status][status-wire], [timeout][status-timeout]
- **PG actually ready:** SQL `pg_is_in_recovery()`; on standby, `pg_stat_wal_receiver` (`written_lsn`, `flushed_lsn`) and `pg_last_wal_replay_lsn()`; on primary, `pg_current_wal_flush_lsn()`. These are separate PG coordinates, not numerically comparable to Raft index. Node also checks that `postmaster.pid` belongs to its PG. [PG poll][poll], [readiness][pg-ready], [PG18 monitoring][pg-monitor]
- **Logs:** logger and forwarded PG stdout/stderr go to daemon stderr; the operator arranges collection, rotation and alerts. Useful markers include `serving as the primary`, `PostgreSQL restarted as a standby`, `stored the backup`, `restore failed`, `Stepdown … calling it off`. Receiving a signal or logging `Node … started` does not replace checking final serving/SQL/replay state. [Logger][logger], [process pipes][process], [promotion][promote], [restart][rejoin]

For blocked COMMIT, distinguish lost quorum, storage latency/error, flush/hook waits and an absent synthetic standby; inspect PG wait events, GUC and node logs together. For lag, distinguish Raft materialization from PG replay. For disk exhaustion, inspect PGDATA, working WAL, ledger, materialized WAL, scratch and backup store: no unified capacity/lag/quorum dashboard or automatic ENOSPC repair was established. Some `latest()/pending()/begin()` errors simply end the current backup attempt: absence of `backup failed` does not establish backup freshness. [Backup loop][backup], [error handling][system-error]

## 5. Operational scenarios

| Task | Manual actions | Automatic actions | Verify outcome | Limits / evidence |
| --- | --- | --- | --- | --- |
| Start / restart Node | Run CLI with the previous ID/config; rule out a second instance | Open state; remove stale mount; restore/rebuild if necessary; start PG standby and election | Node/PG PID, status, SQL, replay; serving for the leader | Port bind prevents local duplicates, not two machines using one ID. [Start][node-start] |
| Stop Node | Send `SIGTERM`/`SIGINT` to the **daemon**, first checking remaining participants | PG fast stop, then Raft handover/close, sender stop and capture detach | Both daemon **and** PG exit, mount/socket released; a new serving primary if needed | Shutdown checkpoint still needs quorum; after a 12 s wait the code closes Raft to release waits. This is not a fixed total stop timeout. [CLI][node-cli], [shutdown][shutdown] |
| Planned leader change | Available operator path is stopping the leader's Node; no separate switchover CLI/API with a target | Shutdown attempts handover; new Node catches up PG, promotes and commits its timeline | New `/primary`, recovery=false, serving; returning former node is standby | Direct `RaftServer::stepdown()` is available to C++ callers/fixtures, not HTTP. Without a successor, handover may fail. [Handover][raft-stop], [API][stepdown] |
| PostgreSQL failure | Observe supervisor and cause of failure; do not start a second PG manually | Poller detects exit: primary fence+stepdown, follower restart; retries failures | PG running in the right role, advancing replay; not just a live daemon | `restart_after_crash=off` prevents independent PG crash restart. [Poll][poll], [retry][backup], [config][node-config] |
| Daemon failure / pause | External service manager and separate checking of PG's fate | Leadership-loss callback fences/kills only when daemon code actually runs | No serving old primary; verify new role and routing | Daemon SIGKILL/pause is not the callback; fork path installs no PG parent-death kill. Complete fencing of this failure is not proved. [Fence][fence], [spawn][process] |
| Proxy failure | Restart proxy or supply an external HA endpoint | Tracker searches for a serving leader after startup | HTTP, new SQL connection, application reconnect | Existing bridges/sessions are lost; proxy failure does not restart Node/Raft. No built-in proxy HA. [Proxy][proxy-start], [documentation][proxy-doc] |
| Change PG settings | Manage actual files/GUC across nodes; coordinate supported PG reload/restart | Node rewrites only its own `pg_raft.conf` on startup | `SHOW`, HBA/TLS connection test, working poll/backup/capture | Editing TOML does not deliver PG config; manual `pg_ctl promote`/restart bypasses the role state machine. [Config][node-config], [init][init] |
| Backup / capacity | Monitor latest backup, leases, free space and store access | Standby creates, verifies and publishes backup; retention updates WAL floor | Successful publication, accessible files, end LSN, trial restore | A fresh name alone does not prove a usable recovery image. [Backup][backup], [store][store] |

**Unsuccessful stepdown.** In an ordinarily running Raft server, `stepdown()` is called off after 32 base election timeouts if no peer takes leadership; the node can remain leader. Shutdown takes a different path: bounded handover wait, then close. Thus requesting handover does not guarantee its completion, and stopping Node does not guarantee availability of the remaining membership. [Timeout][stepdown-timeout], [Raft shutdown][raft-stop]

## 6. Membership and node replacement are different operations

`servers` fixes participants and quorum is `floor(N/2)+1`; no joint consensus / learner admission / online add-remove was found in the inspected config/protocol paths. `needs_backup` prevents a node from starting elections, **but does not make it a nonvoting learner**: it continues voting/replication. [Quorum][quorum], [observation](experiments/lifecycle/README.md)

- **Return the previous ID with its disk:** normal restart, catch-up or restore when retained history is insufficient; membership does not change.
- **Recover a wiped previous ID:** backup + Raft catch-up is supported and tested in a three-node fixture. The old instance must be stopped/isolated; no proved duplicate-ID exclusion protocol was established.
- **Replace the machine retaining its ID:** the operator owns identity, address and state transfer. IP/DNS changes, proxy routing caches and replacement procedures were not separately tested; a recovered wiped member does not prove the entire machine-move scenario.
- **Stop / delete a directory / remove a voter:** these are different actions. Stop and wipe do not reduce `N`; adding, removing or reordering `[[server]]` entries changes ID/quorum interpretation. Safe rolling restart after such edits is not established; do not present it as a membership runbook.

## 7. Persistent state, backup and recovery

| Location relative to `dir/node<N>` | Contents / why needed |
| --- | --- |
| `data/` | PGDATA: pages, transaction status, control/config files; not derivable from an arbitrary remaining WAL suffix |
| `pg/pg_wal/` | Working PG WAL; primary may contain a speculative suffix. `data/pg_wal` is a FUSE mount or hooks symlink onto this directory |
| `raft/ledger/` | Raft entries with their own WAL-payload copies; accepted prefix **and** uncommitted suffix; preallocation/install files have their own lifecycle |
| `raft/term` | Saved current term / vote; resetting it is not an ordinary restart |
| `raft/meta` | Saved checkpoint/apply state and compaction/install boundary; must agree with ledger and materialized WAL |
| `raft/wal/` | Materialized agreed WAL segments/history; restore also supplies missing files from backup. Used by sender/rebuild; not an arbitrarily disposable cache |
| `running`, `backup/`, `restore/`; external store | Unclean-shutdown marker; temporary copies need capacity; store contains full backups and pending leases. Scratch is not a completed backup |

Evidence: [Node paths/start][node-start], [state files][state-files], [ledger format][ledger-doc], [checkpoint][checkpoint], [restore][restore]. Ledger and materialized WAL are separate representations: having a byte copy does not mean all old PGDATA can be reconstructed without the required backup and history.

**Backup mechanism.** A temporary primary takes the initial backup; subsequent backups come from a running standby, never the primary. At staggered deadlines Node runs `pg_basebackup -X stream`, checks system identifier and `pg_verifybackup` (`pg_checksums` for a shut-down image), extracts End-LSN; store copies the tree under a temporary name, syncs it and publishes by rename plus directory fsync. The lease is refreshed until backup/verification completes; shared mtime/clocks affect suppression of duplicate attempts. Loopback backup needs access/HBA and PG walsender, including modes without primary SyncAcker; standby must permit hot standby/backup (`hot_standby=on`, `max_wal_senders>0`) and primary needs `full_page_writes=on`. [Requirements][backup-requirements] [Production][backup], [tools][pg-backup], [publication][store], [policy][backup-policy]

**Retention is not one setting.** Latest backup determines WAL keep-from; compaction is additionally bounded by checkpoint/applied state, WAL deletion by local PG redo floor. If backups do not advance, retained history can grow. No automatic deletion of old full backups was found in Node: `DirBackupStore::remove()` is an API without an operational CLI/policy. An old backup without subsequent retained WAL does not provide arbitrary PITR. [Retention][retention], [compaction][compact], [GC][gc], [remove API][store-read]

| Failure / recovery task | Implemented mechanism | What must not be considered proved |
| --- | --- | --- |
| PGDATA absent / unusable | Restore latest, set up local WAL, replay/catch-up; fallback after failed PG startup exists | Every damaged PGDATA is detected before serving; all pages are automatically repaired. [Start][node-start], [restore][restore] |
| Entire previous Node wiped | In the same fixed membership, obtains Raft history/InstallSnapshot and physical backup | Adding a new voter or safely wiping/cloning arbitrary term/ID. Only an isolated wiped-member case was tested. [Lifecycle](experiments/lifecycle/README.md) |
| Separate loss of ledger, term or meta | State/checksum reading and protocol-based recovery exist; no universal partial-loss procedure established | Deleting one file and trusting remaining PGDATA. A missing state file may read as an initial value; that is not proof of correct repair. [Startup][state-start], [state read][state-read] |
| Loss of `raft/wal` | Materialization from available entries and supplementation with backup WAL are possible | Recovery of only deleted WAL with retained meta/after compaction. The existing rematerialization test deleted **WAL and meta**, keeping ledger. [Test][rematerialize], [checkpoint][checkpoint] |
| Store unavailable / latest corrupt | Dependent restores fail/retry; failed listing provides no new backup/retention keep-from | Automatic fallback to an older usable backup, or indefinite operation without the store: startup, loops and errors differ. `get()` copies files; restore path does not repeat `verify_backup`/system-ID comparison against a live PG. [Read][store-read], [restore][restore], [loop][backup] |
| Former primary has a rejected suffix | Callback fence+kill; managed restart rebuilds working WAL from `raft/wal`; specified cases trigger full restore | WAL rebuild = PGDATA page undo. No unconditional `pg_rewind`/full restore for every divergent suffix; speculative pages particularly need testing in `sync_rep`. [Rejoin][rejoin], [details](commit-barrier-analysis.md) |

**Failure windows.** Restore removes previous PGDATA contents and uses in-place `rsync -a`, without an atomic directory switch or a separate final PGDATA-tree fsync in this path. Creation-time verification does not prove absence of later store corruption. Full Figure 8, failures during restore/install/compaction, ENOSPC and power loss remain untested. Established capabilities provide no numerical RPO/RTO and do not prove durability under arbitrary power loss. [Restore][pg-restore], [plan](experiments.md)

**Static-review clarification.** Ledger install and physical restore have separate recovery stages. Creation-time backup verification is not repeated by `DirBackupStore::get`; numeric WAL coverage does not certify system ID/timeline ancestry. In-place copy has no unified atomic PGDATA switch. [Ordering, assumptions and limits](source-verification.md#recovery).

## 8. Upgrades and rollback

- **Dirac:** controlled shutdown/restart exists; release-to-release migration, rolling upgrade, rollback and mixed-version compatibility are not established. The LMDB → ledger transition document explicitly calls for fresh clusters; the current format does not continue from the old `raft/`. Ledger has a version field and a specific test reads an older `RaftState`; this is not a universal compatibility contract. [Migration note][ledger-doc], [format][ledger-format], [state test][state-test]
- **PostgreSQL minor:** Node selects executable paths, but supplies no separate PG-binary replacement procedure checking Dirac, backup and capture compatibility. Ordinary PostgreSQL rules do not establish safe rolling minor updates here.
- **PostgreSQL major:** the `pg_major_version` comment promises upgrade, but inspected startup/process paths do not run `pg_upgrade` or migrate data format; the setting only selects binaries and the local sender's reported version. Changing `18` to another major is not a migration. [Config][config], [path][init], [start][node-start]
- **Hooks:** a version-specific PG18.7 patch is supplied; the build script requires a matching patch file. A new PG needs patch port/review and module rebuild, not just a libpq/extension replacement. [Build][hook-build]
- **Network/storage compatibility:** framing, serialization and versioned ledger exist; no mixed-version feature negotiation or rolling/rollback compatibility matrix was found. Mixed versions and returning an old binary to changed state therefore remain a separate research task. [Wire][wire], [ledger][ledger-format]

## 9. Takeaways for PGiraffe and limits

**Useful automation:** one Node owns PG role transitions, capture and the local sender; restores an empty previous member; creates standby backups and connects retention to history. The administrator need not manage each internal library as a separate service.

**Additional duties compared with standalone PG:** coordinate IDs/quorum/addresses, supply a shared backup store and capacity for multiple WAL representations, maintain the proxy endpoint, mount or patched PG, preserve quorum-wait conditions, verify former-primary return and cluster readiness. These contracts determine complexity, not simply process count.

**What PGiraffe should hide inside the product:** consistent PG/module/daemon distribution, checks for dangerous GUC and effective HBA, protected service endpoints, stable identity and membership workflow, full progress/backup/space monitoring, verifiable recovery and upgrade/rollback. An operation should expose its completed outcome—“leadership transfer completed”—rather than only “command accepted”.

**Previously confirmed experimentally:** PG18.7 smoke in all four modes; a separate standby backup and recovery of a wiped previous member; managed libpq handover; targeted hook/FUSE tests. [Barrier evidence](experiments/commit-barrier/README.md), [lifecycle](experiments/lifecycle/README.md), [UX/TLS](experiments/user-experience/README.md). Backup/recovery upstream cases used default ledger sync=false; handover/UX used hooks/fsync with both sync flags true. These are different evidence scopes. No new fault experiments were run for this review.

**Open:** production distribution/support matrix, daemon-death fencing, complete PGDATA repair/Figure 8, corrupt/latest backup and store outage, interrupted restore/install and power loss, partial-state loss, safe machine/ID replacement, upgrades and rollback. CLI/HTTP/configuration forms were checked against source; this document does not claim their runtime verification in every mode.

[init]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/init.cc#L12-L109
[pg]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L70-L126
[node-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L174-L382
[init-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_initdb.cc#L1-L48
[proxy-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L217-L271
[proxy-doc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/proxy.md#L25-L33
[store]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L129-L155
[backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L945-L1041
[fuse]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_fuse/fuse.cc#L23-L121
[hook-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/build-pg-raft-postgresql.sh#L1-L73
[node-config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L430-L465
[build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/Jamroot.jam#L4-L60
[proxy-build]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/Jamfile#L10-L25
[pg-restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L434-L459
[upstream]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/README.md#L12-L110
[config]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.h#L10-L104
[installer]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/external/install.sh#L1-L43
[ledger-doc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/ledger.md#L29-L44
[parser]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/config.cc#L9-L133
[promote]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L620-L740
[proxy-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/pg_raft_proxy.cc#L12-L62
[http]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/admin.cc#L162-L217
[sender-socket]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender_server.cc#L25-L66
[hook-socket]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/wal_hook_server.cc#L141-L168
[raft-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/options.h#L5-L52
[node-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.h#L32-L39
[proxy-options]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.h#L19-L36
[node-cli]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/pg_raft_node.cc#L12-L49
[pg-reload]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L248-L252
[tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node_wal_tracker.cc#L146-L204
[poll]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L853-L942
[pg-backup]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L343-L431
[handshake]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/net/server.cc#L43-L95
[sender-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/wal_sender/wal_sender.cc#L265-L295
[leader-tracker]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L53-L120
[status]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/proxy/proxy.cc#L389-L446
[status-wire]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_client_connection.cc#L5-L46
[status-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server_connection.cc#L18-L26
[pg-ready]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/pg_instance.cc#L304-L338
[logger]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/base/logger.cc#L61-L110
[process]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/process/process.cc#L29-L94
[rejoin]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L743-L849
[system-error]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1565-L1568
[shutdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L1045-L1111
[raft-stop]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1531-L1549
[stepdown]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1293-L1308
[fence]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L496-L514
[stepdown-timeout]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1509-L1528
[quorum]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/match_indexes.h#L5-L41
[state-files]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L17-L28
[checkpoint]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L410-L443
[restore]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L385-L427
[backup-policy]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/backup_store.cc#L57-L99
[retention]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/node.cc#L570-L588
[compact]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1339-L1423
[gc]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L1436-L1506
[store-read]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/backup/dir_backup_store.cc#L204-L249
[state-start]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_server.cc#L53-L77
[state-read]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.cc#L1898-L1949
[rematerialize]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/raft_ensemble_rematerialize_test.cc#L24-L50
[ledger-format]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger.h#L7-L60
[state-test]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/raft/ledger_test.cc#L457-L487
[wire]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/net/connection.h#L7-L35
[pg-monitor]: https://github.com/postgres/postgres/blob/f5c41f6681c910b3f69951bf6fb97c6d74605d25/doc/src/sgml/monitoring.sgml#L1726-L1745
[poll-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/status/pg_client.cc#L119-L160
[acker-auth]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/src/node/sync_acker.cc#L133-L184
[backup-requirements]: https://github.com/dirac/pg-raft/blob/c7e4fd01ad32cf56181e77d43352d74adfb33aef/docs/backup.md#L159-L164
