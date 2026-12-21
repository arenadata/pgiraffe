# aravindgopall/libraft

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`ac6776a17aa87c7f7f2701af99972ff08cc28dea`](https://github.com/aravindgopall/libraft/tree/ac6776a17aa87c7f7f2701af99972ff08cc28dea). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/aravindgopall--libraft`. No upstream files changed.

## Architecture

Haskell Raft library with a RaftPostgresT log adapter. PostgreSQL entries contain index, term, command, issuer and hashes. The adapter implements read/append/delete SQL; persistent term/vote and the application state machine are lifted from the enclosing monad. PostgreSQL WAL provides local SQL durability, not the replicated payload. Do not infer a PG-backed StableStore merely from this module name.

[src/Raft/Log/PostgreSQL.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L195) [postgres/entries.sql](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/postgres/entries.sql#L2-L9)

## Protocol findings

Follower vote freshness is term-first and append checks the predecessor. However an empty AppendEntries leaves follower commit unchanged, so an idle follower may not learn a newly committed prefix through heartbeat alone. More seriously, Leader.incrCommitIndex tests the term of the last log entry while advancing candidate N=commitIndex+1. Figure 2 requires term(log[N]), not the unrelated tip. Schedule: old-term N on a majority, current-term tip on leader alone; the helper can commit N prematurely, recreating the §5.4.2 hazard. This is a source-derived counterexample, not an executed distributed failure.

[src/Raft/Follower.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L43-L95) [src/Raft/Follower.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Follower.hs#L105-L135) [src/Raft/Leader.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Leader.hs#L188-L219)

## Execution and recovery limits

The event loop persists changed term/vote before handling actions, then applies committed entries. The PostgreSQL adapter’s range query lacks ORDER BY; ordered suffix transport must not assume SQL physical row order. No transaction combining adapter delete/append, FSM effect and durable applied progress was established. Fixed node configuration, client serial/cache and heartbeat-confirmed read machinery belong to the generic library; no native PG promotion, physical rejoin or PG session migration is implemented by the adapter. A database bootstrap/snapshot cannot be inferred from its log table.

[src/Raft.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L304-L324) [src/Raft/Log/PostgreSQL.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft/Log/PostgreSQL.hs#L139-L178) [src/Raft.hs](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/src/Raft.hs#L548-L580)

## Validation and relevance

Local source review, no Haskell build or test run. Q4/Q8/Q9: persistent interfaces must be composed explicitly. Q16: application persistence is separate from log persistence. Next checks: old-term majority with unreplicated no-op, idle commit propagation, reordered SQL rows, crash during conflicting suffix replacement and dedup cache recovery. BSD3 applies to the inspected library copy; upstream availability is a separate question.

## Source/license boundary

- `aravindgopall/libraft`: public source; license evidence: [LICENSE (BSD-style)](https://github.com/aravindgopall/libraft/blob/ac6776a17aa87c7f7f2701af99972ff08cc28dea/LICENSE).
