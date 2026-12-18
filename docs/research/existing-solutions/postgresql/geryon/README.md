# GeryonProxy/geryon

English | [Русский](README.ru.md)

**Deep update 2026-12-18:** real-package Go1.26.2 tests reproduce vote reset on reopen, unmatched-tail apply and memory/disk suffix divergence. [Harness/output](architecture-analysis.md). Startup/snapshot/error paths are now traced; no distributed PG/SQL-loss experiment was run.

**Deep analysis:** [architecture, failures and recovery](architecture-analysis.md).

**Basis:** source review, 2026-12-17; [`b789fa81a9f316b2398701a32925ed1ea27e0356`](https://github.com/GeryonProxy/geryon/tree/b789fa81a9f316b2398701a32925ed1ea27e0356). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/GeryonProxy--geryon`. No upstream files changed.

## Architecture and active path
Go PG/MySQL proxy embeds a custom Raft for pool configuration, users, backend attachment and cache invalidation. The coordinator constructs/starts the Raft node and FSM. This is **proxy-control WAL + backend PG WAL**, not replication of user database writes. [Construction](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L177-L216), [FSM](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/fsm.go#L49-L132).

Coordinator success means `Node.Propose` appended locally and started replication; it does **not wait for quorum/apply**. [Reply](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/cluster/coordinator.go#L470-L484), [propose](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L898-L930). Leader commit correctly tests the candidate index's term. However follower append logs a WAL write error and continues with success/commit handling, uses the whole local tail as commit bound, and the reviewed term/role changes do not persist hard-state. Candidate vote response handling rejects higher terms but does not require the granted response's term to equal the current election term. [Commit](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L594-L637), [follower](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L505-L555), [vote responses](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L475-L502), [role transitions](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L640-L663).

Conditional risks: delayed granted vote from an older round counts in a new round; disk error followed by restart loses acknowledged control entries; a local-only successful config proposal disappears after leader loss. These are source-derived scenarios, not reproduced experiments. Apply logs FSM failures but still advances lastApplied; API consumers must not equate that cursor with a successfully materialized configuration. [Apply](https://github.com/GeryonProxy/geryon/blob/b789fa81a9f316b2398701a32925ed1ea27e0356/internal/raft/raft.go#L981-L998).

Snapshots/compaction concern proxy metadata; no PG backup/replay/rewind comes from them. Native PG handles rows, WAL/MVCC, commit and sessions. No SQL current-term commitment, primary fencing, SQL ReadIndex or request deduplication is established by proxy consensus. Q4/Q8–Q10/Q13–Q17: useful counterexample separating **proposal acceptance, durable quorum and successful apply**. Deep source review plus three isolated real-package tests using external Go1.26.2; no PG or distributed runtime. Startup/snapshot/success/error paths are traced; complete membership and network fault behavior remain unverified.

## Source/license boundary

- `GeryonProxy/geryon`: public source; license evidence: no root license file identified; permission/terms not established.
