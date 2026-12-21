# extio1/pg_leader

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`14a3e656552ec48bc07114a9d5280ba22d8e4756`](https://github.com/extio1/pg_leader/tree/14a3e656552ec48bc07114a9d5280ba22d8e4756). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/extio1--pg_leader`. No upstream files changed.

## Election-only experiment
PGXS extension registers a background worker at `RecoveryFinished`; shared memory holds term/leader ID and resets them on new shared-memory initialization. It implements randomized election/heartbeat routines, **not replicated log consensus or PG promotion**. The assigned leader is only a shared ID. [Registration/reset](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L48-L77), [state initialization](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/leader_main.c#L95-L112), [assignment](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/node.c#L35-L41).

Follower votes only when a request term exceeds its volatile term. Candidate counts election responses by incrementing a scalar without checking response term or distinct sender at that point. [Vote](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L192-L209), [count](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/src/routines.c#L242-L247). Restart can forget a prior vote/term, contrary to Figure 2 durable election state; repeated/stale responses need targeted testing. No user-data log, index/term freshness, current-term commit, FSM, snapshot or membership protocol exists in these routines. This is a declared election experiment, so absence of SQL/WAL replication is a scope boundary, not a broken promised database feature.

Native PG execution, WAL/replay, MVCC, client commits and failover are unaffected. It does not show how to discard an applied WAL suffix, install PGDATA or reconnect SQL sessions. Q4: educational worker/socket election wiring; Q1–Q3/Q8/Q13–Q17/Q19 remain outside scope. Focused source review, no PGXS build (`pg_config` unavailable), no network/test-stand scripts executed. Do not equate its leader-ID agreement with a safe PG primary election.

## Source/license boundary

- `extio1/pg_leader`: public source; license evidence: [LICENSE (MIT)](https://github.com/extio1/pg_leader/blob/14a3e656552ec48bc07114a9d5280ba22d8e4756/LICENSE).
