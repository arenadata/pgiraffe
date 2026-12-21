# hanzoai/sql


[Deep architecture and executable analysis](architecture-analysis.md).

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`ad40d55ca2242662b5806707aa8ba19845da210c`](https://github.com/hanzoai/sql/tree/ad40d55ca2242662b5806707aa8ba19845da210c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/hanzoai--sql`. No upstream files changed.

**Update 2026-12-18:** Actual main constructs Kine.Store using exact hanzo.ai/ha v1.1.3 client CAS, and supplies no candidate provider. Takeover sees only self: default FinancialSyncStrict rejects with zero remaining healthy standbys; StandardAsync can proceed without cluster-wide ranking. Go1.27.1 was acquired, but selected tests failed setup fetching luxfi/consensus v1.36.95 and luxfi/crypto v1.20.2; zero test cases ran. External server algorithm/durability remains unavailable.

## Reclassification: native PG HA, but external Quasar protocol
This is more than an untouched PG fork: `cmd/sqlha` implements a Go supervisor and fenced proxy using external `hanzo.ai/ha v1.1.3` (Quasar/Kine lease APIs). It is **not an identified local Raft engine**; the exact external client adapter is now reviewed, while the configured authority server algorithm remains unavailable. [Dependency](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/go.mod#L1-L10), [adapter imports](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L25-L31).

Supervisor API chain: read lease -> reject unknown/regressive state -> select from supplied candidates (main supplies none beyond self) -> CAS new epoch -> promote local standby -> advance/assert local PG fence epoch -> publish write authorization. [Read/fail closed](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L638-L663), [candidate](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1030-L1068), [CAS/promote](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L1103-L1132). Demotion clears write authority, sets default read-only, reloads and terminates stale writer backends, returning combined errors; it does not stop PG in that method. Proxy closes active connections when write authorization is lost. [Demotion](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/supervisor.go#L895-L920), [proxy fence](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/cmd/sqlha/pq_zap.go#L384-L397).

Topology: external authority metadata + local PG fence table + native SQL/WAL/physical replication. A fence row checked periodically is not automatically a per-commit SQL token or a proof against direct bypass. Durable user-data quorum is still a native sync-policy/candidate-admission question. No PG WAL Raft index/apply gate, snapshot InstallSnapshot, joint-membership, SQL ReadIndex or client serial dedup established here.

## Source/license boundary

- `hanzoai/sql`: public source; license evidence: [COPYRIGHT (PostgreSQL-style)](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/COPYRIGHT), [LICENSE (MIT)](https://github.com/hanzoai/sql/blob/ad40d55ca2242662b5806707aa8ba19845da210c/LICENSE).
