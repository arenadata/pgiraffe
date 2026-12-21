# sorintlab/stolon: Architecture analysis

English | [Русский](architecture-analysis.ru.md)

Source: `bcea7a7548d5e2af95025cefbfd526f98c15b5e6`; review 2026-12-18. Bounded source analysis; no upstream changes.

## Desired state and completed data state

An elected sentinel writes revision-CAS ClusterData through the DCS. Keepers converge generations into PG roles/configuration; proxies consume the designated master. etcdv3 election uses leased concurrency.Election; backend log/vote/snapshot durability is external to Stolon. go.mod pins the etcd client revision 8a03d2e9614b, not the deployed server revision. This analysis does not infer a server's persistence settings from client dependencies. [1](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120)

During sync replacement sentinel retains previous synchronous standbys while adding new ones, creating an old+new intermediate set. It publishes Spec, and keeps Status synchronous participants intersected with Spec. Failover eligibility uses reported and specified sync sets; raw desired state is not accepted as proof of completed replication. Minimum synchronous count can add a fake participant that blocks commits rather than silently relaxing. These are generation/convergence transitions, not Raft voter membership. [2](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1368-L1436)[3](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040)

Keeper startup restricts normal-user HBA until configured standbys are in sync, then promotes/manages slots. It distinguishes rewind from resync and records local progress after successful convergence. On GetClusterData failure the state-machine iteration returns; it does not stop PG in that error branch. Proxy has an independent timeout that stops listening and closes connections. Thus proxy timeout fences managed traffic but does not, by itself, close a direct PG connection to a disconnected keeper. [4](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)[5](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335)

## Crash and client boundary

DCS ClusterData, keeper local state and PGDATA are independent stores. A crash between desired-generation publication and PG action retries convergence; a crash after PG action and before local progress requires actual role/config re-observation. DCS snapshots are no physical basebackup. An old primary returning must be repaired with timeline/WAL-aware rewind or full resync, not by truncating a metadata log. No per-SQL Raft applied cursor is involved. [4](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)

SQL and follower reads retain native PG snapshots/replay. Existing sessions close on proxy destination replacement/timeout; in-flight COMMIT may be unknown and is not deduplicated by ClusterData generations. A deployment restricting traffic to proxies has a different fencing contract from one allowing direct users. Whole-host pauses and external store server durability remain unverified. No Stolon distributed/author tests executed; source traces establish the listed transition and timeout branches, not end-to-end acknowledged-history preservation.

## PostgreSQL and protocol boundaries

WAL insert/write/flush, buffer eviction/checkpoint/FPI, streaming feedback/slots, pg_xact/ProcArray/snapshots/locks and redo remain native PG in the traced paths; orchestration reconfigures synchronous settings and invokes promote/rewind/clone. No per-record Raft hook or custom resource manager was established. Normal synchronous primary COMMIT waits before ProcArray removal; page changes/local commit status, visibility, follower replay and successful client reply are distinct. Cancellation/settings overrides/restart require separate handling. See [native boundary trace](../pg-integration-boundaries.md). Existing transaction snapshots are not refreshed by a metadata read barrier.

| Requirement → implementation | Evidence status |
|---|---|
| Figure 2 stable vote/log before response | External DCS server contract/version not verified here; PG data certificate is separate |
| §5.4/§5.4.2 election and current-term commit | External server protocol not source-proved; keeper data eligibility is separate |
| §6 membership | Control voters, synchronous ACK participants and PG eligibility are distinct |
| §7 snapshot/install | Control snapshot does not contain PGDATA or repair speculative pages |
| §8 reads/retries | No general SQL ReadIndex, durable request/result dedup or transaction migration established |

## Explicit Q1–Q20 disposition

| Q | Disposition in this architecture |
|---|---|
| Q1 | Native WAL headers retained; control metadata separate |
| Q2 | Control progress is not a complete-record WAL end LSN |
| Q3 | Control election/lease generation separate from PG timeline |
| Q4 | Separate durable control state plus PG WAL/data, as traced above |
| Q5 | Control command/rule boundary, not each native WAL record |
| Q6 | No native term-start WAL publication certificate established |
| Q7 | No RM_RAFT_ID integration in traced path |
| Q8 | No native term-to-WAL map established |
| Q9 | Control snapshot progress/configuration; PG checkpoint separate |
| Q10 | Physical prefix relies on PG history/eligibility, not equal control index |
| Q11 | Offline rewind/rebuild or external rejoin policy; control truncation insufficient |
| Q12 | No measured divergence/admission bound in this pass |
| Q13 | No rewind-versus-rebuild benchmark executed |
| Q14 | Native PG may persist speculative pages; no prevention mechanism established |
| Q15 | Physical clone/catch-up separate from control snapshot/admission |
| Q16 | Native sync wait supplies normal primary visibility ordering, not a universal control certificate |
| Q17 | Control metadata barrier does not filter speculative SQL snapshots |
| Q18 | No new SQL publication-gap mechanism established |
| Q19 | Native standby conflicts remain; no own-lock ReadIndex solution established |
| Q20 | No native inherited-WAL current-term certification established |

Statuses are evidence boundaries, not product correctness certification. Source review is partial wherever the project-specific section says partial; absence outside project scope is not a defect.

## Immutable evidence

1. [`internal/store/etcdv3.go:88–120`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/internal/store/etcdv3.go#L88-L120)
2. [`cmd/sentinel/cmd/sentinel.go:1368–1436`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1368-L1436)
3. [`cmd/sentinel/cmd/sentinel.go:1005–1040`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/sentinel/cmd/sentinel.go#L1005-L1040)
4. [`cmd/keeper/cmd/keeper.go:1040–1064`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/keeper/cmd/keeper.go#L1040-L1064)
5. [`cmd/proxy/cmd/proxy.go:297–335`](https://github.com/sorintlab/stolon/blob/bcea7a7548d5e2af95025cefbfd526f98c15b5e6/cmd/proxy/cmd/proxy.go#L297-L335)
