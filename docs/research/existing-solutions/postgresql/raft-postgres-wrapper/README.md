# tarunannapareddy/raft-postgres-wrapper

English | [Русский](README.ru.md)

See the [architecture analysis](architecture-analysis.md) for connected paths, state, failures and evidence limits.

**Basis:** source/deep recheck, 2026-12-18; [`3977d25f93559bf5e33a0ff994dfed72670bda93`](https://github.com/tarunannapareddy/raft-postgres-wrapper/tree/3977d25f93559bf5e33a0ff994dfed72670bda93). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/tarunannapareddy--raft-postgres-wrapper`. No upstream files changed.

## Actual architecture

Python Flask Raft-like application wrapper with CartDAO/psycopg2. Term, log, staged payload and commitIdx are process memory. Followers record staged commands; only a node whose current status is LEADER executes CartDAO inside commit(). Consequently this is not replicated PostgreSQL application state on every FSM, nor a physical-WAL implementation. The index’s generic command-after-consensus description needs this narrower qualification.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L12-L25) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L243-L301) [CartDAO.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/CartDAO.py#L23-L32)

## Protocol and ACK

Vote requests use commitIdx and staged presence rather than durable last-entry term/index; no persisted votedFor exists. The confirmation loop marks any HTTP response as a confirmation, without checking returned term or an append-success field. On quorum-shaped response counts the leader executes its local DAO and notifies followers asynchronously. There is no predecessor term/index check, durable matching prefix or current-term-entry commit rule equivalent to Figure 2. A higher-term rejection can therefore be counted by the request path; model this before interpreting its “majority” as consensus.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L60-L101) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L167-L200) [node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L234-L281) [server.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/server.py#L55-L60)

## Recovery, clients and applicability

PG persists local DAO commits using native transactions; it does not persist consensus state. Restart resets protocol progress; catch-up sends only the last log item and no state snapshot. Static peers, no durable membership protocol, no request-serial/result deduplication and no fresh-read quorum barrier were established. Native PG sessions and WAL replay remain outside the wrapper. No Flask/PG cluster was launched. An AST harness ran the actual spread_update/commit methods with transport/DAO doubles: rejecting truthy responses count as confirmations, follower progress omits DAO, and DAO failure follows cursor advancement. Use as a negative boundary example for Q4/Q8/Q9/Q15/Q16 and §8; not as a crash-safe cluster. Network/PG tests of higher-term responses, follower contents, restart and lost-reply create_cart remain unrun.

[node.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L117-L129) [server.py](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/server.py#L10-L40)

## Source/license boundary

- `tarunannapareddy/raft-postgres-wrapper`: public source; license evidence: no root license file identified; permission/terms not established.
