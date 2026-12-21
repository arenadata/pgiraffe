# Commit-barrier checks: evidence and reproduction

English | [Русский](README.ru.md)

2026-12-18; Dirac `c7e4fd01ad32cf56181e77d43352d74adfb33aef`. Findings and source links: [commit-barrier analysis](../../commit-barrier-analysis.md).

## Executed results

- [56 upstream component cases](component-results.json): ledger 23, rematerialization 1, tracker 7, rebuild 5, FUSE ops 20. These are original tests, without implementation-source changes. The ensemble fixture uses `no_sync=true`.
- [Four upstream three-node runs](node-smoke-results.json): FUSE/hooks × fsync/sync_rep, actual PG18.7 and proxy, ordinary writes/replay and leadership handover, 800 then 1200 history rows. The fixture leaves ledger sync flags at their defaults. FUSE runs use the same patched PG build with hooks inactive, rather than a separately built stock binary.
- [Two additional Raft/tracker cases](tracker_barrier_probe.cc): both followers stop before a new flush. The fsync mode stays pending and does not materialize the segment; closing the leader fails it. The sync_rep mode returns local flush while commit wait stays pending; fencing fails the wait. Uses actual Raft/tracker and the upstream `no_sync` fixture, not PostgreSQL or a storage-failure model.
- [Real FUSE mount results](fuse-results.json), produced by [fuse_barrier_probe.cc](fuse_barrier_probe.cc): `O_DSYNC/O_SYNC` do not invoke tracker fsync on Linux `6.17.0-23-generic`; explicit fsync does. Final-name create remains passthrough; temp-close-rename-reopen attaches capture. The recording tracker measures callback reachability; it does not implement consensus. libfuse logged a bad-device-descriptor diagnostic during unmount after the completed assertions; the probe exited 0.
- [Six PG caller checks](native-results.json), produced by [native_hook_probe.py](native_hook_probe.py): native SyncRep cancellation; hook F under fdatasync/open_datasync; hook C cancellation/page checkpoint; local/off bypass. One native case runs without the module; five use original `pg_raft_wal` in patched PG. F checks record the actual tested backend WAL sync method and verify cancel delivery. A controllable Unix endpoint **replaces Raft**. Its response is test permission, not a quorum decision.

The composite evidence does not establish power-loss safety, complete repair of speculative PGDATA, or interrupted snapshot/backup installation. A successful handover is not a proof of those failure cases. Exact scope, dependency/archive hashes and build changes are in [evidence-summary.json](evidence-summary.json). [Native source checks](native-source-checks.json) match five immutable PG source files against the verified release tarball.

## Preserved environment

Full logs, downloaded archives, dependencies, patched PG source/build/install, original C++ build-copy and test data are preserved under:

`/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb`

The original pinned checkout is clean. No user PostgreSQL instance was used. Successful component runs used an external-cache `TMPDIR`; the first build-time component run used the upstream temporary-directory default and cleaned it on exit. PG caller probes use unique temporary Unix sockets and cache-local PGDATA. Node tests use their upstream loopback ports; verify that 15530–15532, 15540–15542, 15550 and 15660–15664, plus local sender socket names `.s.PGSQL.35530`–`.35532`, are unused before rerunning.

Build environment: Ubuntu GCC13/C++23, Boost 1.90.0 plus the project's two serialization patches, cxxopts 3.3.1, toml11 4.4.0, libfuse 2.9.9, liburing 2.5 and system OpenSSL. Dependency archives were checked against project checksums; Ubuntu development packages were extracted into the cache, not installed globally. Build-copy changes redirect dependency paths, remove `-Werror` for GCC's PCH `#pragma once` diagnostic and add the two probe targets. Implementation source files remain unchanged.

PG18.7 tar SHA256: `19c2dc7d8520e10532d082b43c36c4d2dcc6cd9e40506c6f598e7338f84bbde7`. Tag commit: `f5c41f6681c910b3f69951bf6fb97c6d74605d25`. Both supplied PG patches were applied, then PG and `pg_raft_wal` built into `pg-install`; `pg-test-install/18` links to it for upstream tests. Cache scripts/logs record preparation: `prepare-build.py`, `boost-resume.log`, `build-postgres.sh`, `pg-build/`, `pg-raft-build-2.log`, `probe-build.log`, `node-smoke-build-3.log`.

The delta recheck parsed both Mermaid diagrams with parser 11.12.2 and reran the six strengthened PG probes plus FUSE/fsync `node_test` with explicit parameter logging. New logs remain in `/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-barrier-delta-review-gs8hrc1b`; `evidence-summary.json` records them. Other results refer to the initial runs.

## Reusing the prepared build

Use fresh probe work directories; the PG probe expects new PGDATA. These commands rerun checks and may take several minutes. They do not prove any additional guarantees beyond the scopes above.

```bash
pgiraffe_cb_cache=/home/gremsnoort/ARENADATA/research-cache/pgiraffe/dirac-commit-barrier-qyuuz2jb
pgiraffe_cb_repo=/home/gremsnoort/ARENADATA/github/orioledb/postgres/PGiraffe
pgiraffe_cb_evidence="$pgiraffe_cb_repo/docs/research/existing-solutions/postgresql/dirac-pg-raft/experiments/commit-barrier"
pgiraffe_cb_variant=gcc-13/debug/cxxstd-23-iso/link-static/visibility-hidden
export TMPDIR="$pgiraffe_cb_cache/component-runtime"
export LD_LIBRARY_PATH="$pgiraffe_cb_cache/deps/lib"

"$pgiraffe_cb_cache/pg-raft-build-copy/bin/$pgiraffe_cb_variant/tracker_barrier_probe" \
  --run_test=probe_fsync_without_quorum,probe_sync_rep_without_quorum

"$pgiraffe_cb_cache/pg-raft-build-copy/bin/$pgiraffe_cb_variant/fuse_barrier_probe" \
  "$(mktemp -d "$pgiraffe_cb_cache/recheck-fuse-XXXXXXXX")"

python3 "$pgiraffe_cb_evidence/native_hook_probe.py" \
  --pg-bin "$pgiraffe_cb_cache/pg-install/bin" \
  --work-dir "$(mktemp -d "$pgiraffe_cb_cache/recheck-native-XXXXXXXX")"

# Upstream three-node test; choose one of the four capture/wait combinations.
PG_RAFT_INSTALL_DIR="$pgiraffe_cb_cache/pg-test-install" \
PG_RAFT_WAL_CAPTURE=hook PG_RAFT_COMMIT_WAIT=sync_rep \
  "$pgiraffe_cb_cache/pg-raft-build-copy/src/node/bin/$pgiraffe_cb_variant/node_test"
```

The five component binaries are under `pg-raft-build-copy/src/{raft,node,wal_fuse}/bin/<variant>/` with the names in `component-results.json`.

To rebuild probes in another prepared source copy, copy the two `.cc` files into `probes/` and add these targets to its `Jamroot.jam` (never the pinned checkout):

```text
exe fuse_barrier_probe : probes/fuse_barrier_probe.cc src/wal_fuse//libs ;
exe tracker_barrier_probe : probes/tracker_barrier_probe.cc src/node//libs src/raft//raft_test src/base//testing ;
```

Build using that environment's b2: `b2 -j1 fuse_barrier_probe tracker_barrier_probe variant=debug`. Assertions must remain enabled. `tracker_barrier_probe.cc` imports the upstream tracker fixture; select the two `probe_*` cases shown above. A fresh-host dependency build is not automated by these probe files.
