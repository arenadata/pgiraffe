# Dirac client and recovery checks

English | [Русский](README.ru.md)

2026-12-21; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`, PostgreSQL/libpq 18.7. [Results and scope](results.json). Implementation sources match between the original checkout and build copy. The build reuses earlier dependency adaptations; this check adds a separate probe and build target. This supplements the [earlier barrier checks](../commit-barrier/README.md).

## Checks performed

| Check | Result | Limit |
| --- | --- | --- |
| `proxy_test`: 3 cases | Asio, epoll and io_uring: waiting for a serving leader, closing a primary-port connection, reconnecting, separate node ports and wait-window expiry | Real Raft, but echo-server backends rather than PostgreSQL |
| `raft_ensemble_needs_backup_test`: 1 case | `needs_backup` survives restart; the node does not start elections but continues voting and replication | The fixture uses `no_sync=true`; this is not a disk test |
| `node_backup_test`: 1 case | A real standby created and verified a backup; the restored database contains 100000 `pgbench_accounts` rows | Hooks/fsync, ledger sync flags default to false; normal completion |
| `node_recovery_test`: 1 case | An existing member's entire directory was wiped and recovered; InstallSnapshot and another restore were observed, then replay caught up and 1200 history rows matched | The same fixed three-member configuration, not adding a fourth member or interrupting installation |
| Custom libpq probe: 1 scenario | Real PG instances, epoll proxy, controlled stepdown with an open transaction; results below | Hooks/fsync only, both sync flags true; not power loss or a lost COMMIT reply |

No tests were skipped. pgbench messages saying “table does not exist, skipping” are not skipped tests.

## libpq observation

The [cluster probe](client_lifecycle_probe.cc) starts three nodes and a proxy, then invokes the normal `stepdown` on command. The [controller](client_lifecycle_probe.py) calls libpq directly:

- Before handover: row `id=1` acknowledged; a custom GUC, temporary table and prepared statement set; `id=2` inserted in an open transaction without COMMIT.
- Old connection after handover: `PGRES_FATAL_ERROR`, `CONNECTION_BAD`, no server SQLSTATE field; the error text reports connection loss.
- A new connection through the same proxy endpoint: `id=1` exists and `id=2` does not; the GUC, temp table and prepared statement are absent; PG serves as primary.

This checks one concrete libpq scenario. It does not establish one SQLSTATE for all drivers/failures, test deduplication or resolve an unknown outcome after losing a COMMIT reply.

## Reproduction

Saved build and dependencies: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`. Full logs from the new runs and probe working data: `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-all-questions-414raxks`. Upstream fixtures cleaned up their own test data. All PG instances were isolated; no user databases were used.

Upstream tests need free ports 15640–15643; 15560–15562, 15570–15572, 15580–15581; 15600–15602, 15610–15612, 15620. The Raft fixture selects its own HA ports. The probe uses 27430–27432, 27440–27442, 27450–27453, 27460 and local sender socket names 47430–47432. Check their availability; do not stop unrelated processes.

For upstream tests in the prepared build copy, use cache-local `TMPDIR` and `LD_LIBRARY_PATH=<cache>/deps/lib`, and set `PG_RAFT_INSTALL_DIR=<cache>/pg-test-install`, `PG_RAFT_WAL_CAPTURE=hook`, `PG_RAFT_COMMIT_WAIT=fsync`. Build and run one b2 target at a time from `results.json`; these are six cases, not the entire upstream suite.

For the custom probe, copy the `.cc` file into the build copy's `probes/` and add to its `Jamroot.jam`:

```text
exe client_lifecycle_probe : probes/client_lifecycle_probe.cc src/node//libs src/proxy//libs ;
```

Build `b2 -j1 client_lifecycle_probe variant=debug`, then run the controller:

```text
python3 client_lifecycle_probe.py \
  --probe <build-copy>/bin/gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden/client_lifecycle_probe \
  --pg-install <cache>/pg-install \
  --install-layout <cache>/pg-test-install \
  --work-dir <new-empty-directory>
```

The probe shuts down its cluster and leaves results and PGDATA in its own directory. These commands do not automate dependency installation on a new host.

**Not checked:** power loss, crashes during restore/install, all PostgreSQL write/publication paths and all client libraries. Safe dynamic membership changes were not tested: no such mechanism was found in the inspected configuration/protocol paths.
