# Executed checks and their limits

English | [Русский](deep-tests.ru.md)

2026-12-18. This ledger distinguishes executed evidence from source-derived schedules. Revisions are in [source-manifest.json](source-manifest.json); exact library revisions and contracts are recorded in the corresponding deep dossier. PASS means the stated assertion held, including assertions demonstrating a defect. It does not certify the whole system.

| Target | Executed check and observation | Scope / portable evidence |
|---|---|---|
| Native PostgreSQL17.6 | A primary blocked in SyncRep hides an insert from a fresh primary snapshot; a replayed standby sees it. Cancel releases the local commit. Separate process kill/restart exposes a later local commit without the required remote ACK set | Actual isolated primary/physical standby, official image pinned by digest. No Raft/election/power-loss claim. [Procedure, JSON and logs](experiments/native-syncrep-boundaries.md) |
| Geryon | Three added tests call real pinned-package methods: reopen loses vote; receiver accepts unchecked local tail; memory conflict replacement leaves old persistent entries | Go1.26.2 external overlay; no listeners/PG. [Harness](geryon/geryon_boundary_test.go), [output](geryon/geryon-boundary.log) |
| PySyncObj0.3.8 | First vote granted; a second candidate rejected in the same process; journal reopen resets term; second candidate then receives same-term vote | Exact allowed dependency floor, capturing transport/no sockets. Root independently reran. Not all installed Patroni versions. [Harness](patroni-raft/experiments/pysyncobj_restart_vote.py), [results](patroni-raft/experiments/results.txt), [version/source limits](patroni-raft/architecture-analysis.md) |
| etcd/raft3.6.0 | Consume Ready; omit Advance; further ticks do not redeliver the same Ready. Advance permits next Ready (positive control) | Actual pinned library, no C/PG. Shows stalling, not automatic retry or a failed-write positive ACK. [Harness/output](pgelephant-pgraft/architecture-analysis.md) |
| Python wrapper | Three source-method schedules: truthy rejection counted as replication confirmation; follower applies without DAO; DAO exception after cursor advance | Actual AST-selected methods with transport/DAO doubles; no network or SQL DB. [Harness/output](raft-postgres-wrapper/architecture-analysis.md) |
| ClusterGuard control | Five selected author tests: three tail-repair cases, rejected FSM snapshot, real3→5 controller membership | Real local Raft nodes for membership, temporary stores; no PG. PASS2.007s. [Output](clusterguard-ha/clusterguard-recovery-membership.log) |
| ClusterGuard PG orchestration | Five selected author tests: fence/verify/promotion ordering, rollback behavior, rewind failure→reclone, both repairs fail, source-loss binding | Mocks/doubles, no PG utilities executed. PASS0.004s. [Output](clusterguard-ha/clusterguard-pg-orchestration.log) |
| Patroni quorum resolver | Pinned tests/test_quorum.py:19 tests PASS | Python3.12 unit policy tests; no PG/DCS deployment. [Results](patroni-raft/experiments/results.txt) |
| Multigres | Selected policy/transition tests PASS, go/common/consensus0.008s | Go1.26.2 author unit tests, no distributed PG. [Results](patroni-raft/experiments/results.txt), [policy trace](multigres/architecture-analysis.md) |
| ShardPG | RDL storage module suite:2 tests PASS, rerun in deep pass | Isolated compiled C module; no patched PG, wire transport or full baseline install. [Current log](shardpg/shardpg-rdl-deep.log) |
| Quan Go line | Actual Wal.Append and reopen serves frame, PASS0.014s | Go1.25.3 module test, not Rust sender or PostgreSQL. [Log](quan-postgres-db/quan-go-reopen.log) |
| DB Branch | Two raftstore and three replication tests PASS | Go1.27.3 real packages; replication tests use mocked data service. [Commands/logs](db-branch/experiments/commands.txt), [storage](db-branch/experiments/db-branch-test.txt), [replication](db-branch/experiments/db-branch-replicate-test.txt) |
| Gorgona | Actual demote_node called with mocked failed subprocess; state becomes STANDBY/fenced=True | No real systemctl or service touched. [Harness](gorgona/experiments/gfm_stop_failure.py), [result](gorgona/experiments/extra-results.txt) |
| pgControlPlane | Prototype test PASS; external-copy production internal reconciler compile fails (unused query/invalid type assertions) | Original tree unchanged. Prototype PASS does not validate production target. [Results](gorgona/experiments/extra-results.txt), [build-target trace](pg-control-plane/architecture-analysis.md) |
| Hanzo SQLHA | Selected tests **did not run**: setup failed fetching inaccessible luxfi modules, despite available Go1.27.1 | Zero test cases executed. External library/server source remains a boundary. [Failure record](gorgona/experiments/extra-results.txt), [actual-runtime trace](hanzo-sqlha/architecture-analysis.md) |

## Prior-pass evidence retained

- ShardPG: one standalone membership-machine test and earlier two-test RDL run, [membership log](shardpg/shardpg-membership-test.log), [RDL log](shardpg/shardpg-rdl-test.log). The later RDL run is not an additional distinct test suite.
- dreamoutbox: upstream C core simulation and separate two-case receiver/persistence harness, [simulation](dreamoutbox-pg-raft/dream-core-test.log), [harness](dreamoutbox-pg-raft/boundary-test.c), [output](dreamoutbox-pg-raft/boundary-test.log). The synthetic shorter empty RPC does not prove a reachable native-sender SQL-loss schedule; [qualification](dreamoutbox-pg-raft/architecture-analysis.md).
- ClusterGuard: earlier three-node authorization-read/FSM-delay/deadline/quorum-loss test, PASS1.855s, [output](clusterguard-ha/clusterguard-auth-test.log). Control authorization only.

## Source findings without an executed system counterexample

PolarDB missing metadata fsync, ProtectDB missing ledger files, Orochi worker/backend disconnect, PgFacade conflict/apply errors, PgVisor lost-reply replay, VALKV compacted FSM restart and conditional pg-agent quorum separation were independently source-checked where specified in [independent reviews](independent-review.md). No full product power-loss/SQL-loss experiment is claimed for them. The 39 dossiers expose their remaining limits rather than promote static hypotheses into runtime results.

Docker probe containers/network/volumes were task-specific and removed. The three failed setup attempts are retained with the successful native run; they are not failed safety tests. Original source trees/pins and working user services are preserved. Build preparation used external caches/isolated copies; absent PATH tools alone were not treated as conclusive blockers. No whole Rust/Java/patched-PG build or production benchmark was completed in this pass.

## Reproduction recheck2026-12-18

The portable PySyncObj harness now requires an explicit source path and checks package hashes. The broken post-copy relative path was fixed; rerun on exact0.3.8 confirmed the result, and wrong-source control failed before import. [Procedure/result](patroni-raft/experiments/README.md). Other runtime tests were not rerun in this quality pass.
