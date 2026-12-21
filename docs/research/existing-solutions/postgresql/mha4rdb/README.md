# turtacn/mha4rdb

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`db44683bb6e940b1b6733c92151480d00c4c743c`](https://github.com/turtacn/mha4rdb/tree/db44683bb6e940b1b6733c92151480d00c4c743c). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/turtacn--mha4rdb`. No upstream files changed.

## Design repository, delegated engine assumption
Input's unpinned candidate; HEAD resolved 2026-12-17. Tracked tree supplies Markdown designs/diagrams/license, no executable agent/adapter/Raft implementation found. README assumes Vastbase already provides or integrates Raft and exposes management APIs; the illustrated `raft/` directory is a proposed layout, not checked-in engine code. [Assumption](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/README.md#L8-L27), [prerequisite](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/README.md#L44-L52).

Retain as design context, not an available PostgreSQL consensus solution. Data/control log payload, stable vote/commit/apply, fencing, membership/bootstrap, snapshots and client guarantees cannot be traced from diagrams. No claim about private Vastbase internals is made. Bounded tracked-tree/design verification; no build/tests possible. Q1–Q20 remain unspecified by accessible implementation. Next: obtain/pin actual component source/API, if published.

## Source/license boundary

- `turtacn/mha4rdb`: public source; license evidence: [LICENSE (Apache-2.0)](https://github.com/turtacn/mha4rdb/blob/db44683bb6e940b1b6733c92151480d00c4c743c/LICENSE).
