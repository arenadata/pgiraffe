# vontikov/pgcluster

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5`](https://github.com/vontikov/pgcluster/tree/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/vontikov--pgcluster`. No upstream files changed.

## Finding and real path
Go PG HA agent uses an **external mutex/dictionary service**, Stoa or etcd. It does not embed a Raft log containing PG writes. Stoa is a separate dependency (`811098950613`); its exact downloaded client/mutex module was examined during deep review; complete server consensus/time semantics remain outside the established scope. The adapter opens a Stoa mutex/dictionary or an etcd leased concurrency mutex. [Stoa](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/stoa.go#L28-L69), [etcd](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/storage/etcd.go#L34-L88).

A replica tries the mutex; if successful it promotes local PG, waits until recovery ends, then publishes master-info. No WAL quorum certificate or last-log freshness check appears on that traced promotion path. An alive master check only tests PG availability; external lease loss is not itself a PG data fence here. [State/action](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/sentinel/sentinel.go#L267-L360). Promotion creates a native PG trigger file and polls recovery; backup is a separate PG lifecycle. [PG action](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/internal/pg/pg.go#L310-L365).

```text
mutex + master-info -> external Stoa/etcd consensus
SQL -> stock PG -> native WAL streaming/replay
mutex winner -> native PG promotion -> dictionary publication
```

Control-store snapshots/membership do not install PGDATA or certify the promoted WAL prefix. Native sync settings, if configured externally, must be connected to candidate eligibility; this agent's mutex competition alone does not provide that proof. SQL execution/visibility and commit feedback remain native, not Raft FSM apply. No SQL ReadIndex, retry deduplication or connection migration was established; `gateway` here serves HTTP control/metrics, not a PG-wire consensus path.

## Evidence, risks and PGiraffe
Focused source review of adapters, sentinel and PG actions; no author tests or services run. Conditional scenario: a stale replica wins an external mutex after the old PG becomes unreachable; without a data-admission rule it can promote while missing acknowledged WAL. This is not a reproduced loss. Q4/Q8–Q10/Q13–Q17: demonstrates why external consensus needs **both** data-history eligibility and enforceable primary fencing. Deep review confirms that checkMaster only tests PG Alive and does not consume session-loss fencing; master changes use Stop/Backup/Start. Remaining: full Stoa server semantics, enforceable lease-loss stop and deployment data eligibility. Not a data-plane Raft reference.

## Source/license boundary

- `vontikov/pgcluster`: public source; license evidence: [LICENSE (MIT)](https://github.com/vontikov/pgcluster/blob/86e4b03ab94c66b3d8e9a1d31d7f6ff8a4d3f6c5/LICENSE).
