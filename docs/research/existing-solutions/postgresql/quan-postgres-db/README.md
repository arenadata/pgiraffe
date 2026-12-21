# jianshangquan/quan-postgres-db

**Deep recheck, 2026-12-18:** Rust remains an archive-fed volatile Raft prototype with apply-progress and matching-prefix gaps. The separate Go Wal.Append durability/reopen path was traced and its real module reopen test passed; this does not establish a Go consensus protocol or synchronous SQL durability.

[Detailed architecture analysis](architecture-analysis.md): traces, state, crash windows and Q1–Q20 answers.

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-18; [`f407e6d251485ec7462f9e3d471e1ff4a4301ac4`](https://github.com/jianshangquan/quan-postgres-db/tree/f407e6d251485ec7462f9e3d471e1ff4a4301ac4). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/jianshangquan--quan-postgres-db`. No upstream files changed.

## Finding and correction to the discovery profile

The Rust line is an archive-fed storage prototype. Its shipped compute Dockerfile uses stock `postgres:16-bookworm`; it does not demonstrate a patched buffer-manager integration. `archive_command` posts completed WAL segments to HTTP. No synchronous-commit or PG WAL-flush hook connects SQL success to this Raft quorum in the reviewed compute configuration. The initial inventory's “patched PG16 compute” description was too broad for this selected line. [database-rust/compute/Dockerfile](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/Dockerfile#L1-L14) [database-rust/compute/postgresql.conf](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/postgresql.conf#L1-L11) [database-rust/compute/scripts/archive_wal.sh](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/scripts/archive_wal.sh#L1-L26)

```text
native PG local COMMIT -> WAL archiver -> HTTP/gRPC AppendWal
 -> in-memory Raft -> object-store WAL -> asynchronous pageserver fan-out
```

The archive script derives demo positions from only the final segment-filename word, setting start and end equal. These are not verified native byte LSNs across segment/log boundaries. [database-rust/compute/scripts/archive_wal.sh](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/compute/scripts/archive_wal.sh#L1-L26)

## Log and protocol

`Command` contains timeline creation or an AppendWal byte payload. Raft term, vote, entries and commit/applied cursors live in `RwLock<State>` and reset on construction. Object storage holds applied output, not a recoverable Raft log or durable vote. Therefore Figure 2's stable state is absent: a restart can forget a prior vote and accepted entries. This limitation is established by code, not just README. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L67-L111)

Vote freshness compares last term then index. Replication checks higher terms, updates peer progress and only counts current-term entries for commitment. However election completion calls `become_leader` without a final check that the original campaign's role/term still applies after awaiting RPCs. Inject an intervening valid AppendEntries while vote replies are pending. This is a source-derived race candidate, not an observed split-brain. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L266-L329) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L343-L414) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L485-L569)

**Matching-prefix correction:** follower handler returns its entire local tail as `match_index` and caps commit by local tail rather than last matched entry. However ordinary `replicate_to` sends the entire suffix: an empty prev=2/commit=5 heartbeat is not an established endogenous schedule. Concrete source-derived path: a new shorter leader with tip=2 receives inflated match=5 from a follower retaining an uncommitted tail, sets next_index=6, then the next sender slice `[6..]` can panic with log length 3/4. This is not runtime reproduced. [Full trace and limits](architecture-analysis.md).

No snapshot installation, compaction, durable membership transition, no-op at election or request-bound linearizable read protocol was found in the complete 619-line Raft module. Peer configuration is static. These are unsupported features, not claims about another branch.

## Apply, PostgreSQL and clients

`apply_loop` increments `last_applied` before awaiting object-store application; a failed write is logged and the cursor is not rolled back. `propose` treats `last_applied >= target` as success, so it can observe progress before the effect completes. Fault test: delay/fail `put_wal` after the cursor increment and inspect the RPC response. S3 persistence cannot be inferred from that response alone. [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L177-L259) [database-rust/src/raft/mod.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/raft/mod.rs#L416-L480)

Pageserver fan-out runs in a spawned task; failure is a warning rather than a durable retry protocol. Its decoder accepts a custom `FPI1` framing format; this is not PostgreSQL's native WAL record decoder. Unknown bytes are collected while reported application can still advance through `end_lsn`. Raw archived PG segments therefore do not establish complete PG redo. [database-rust/src/rpc/safekeeper.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/rpc/safekeeper.rs#L27-L69) [database-rust/src/wal.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/wal.rs#L1-L52) [database-rust/src/apply.rs](https://github.com/jianshangquan/quan-postgres-db/blob/f407e6d251485ec7462f9e3d471e1ff4a4301ac4/database-rust/src/apply.rs#L26-L78)

The HTTP client follows leader hints and retries seeds. This is storage-request routing, not migration of PostgreSQL sessions. There is no durable client-serial/result deduplication path established here. Restart/bootstrap from a selected consensus history and repair of a former compute were not implemented by the inspected paths.

## Evidence and applicability

Rust consensus/archive/apply and separate Go file persistence were source reviewed. No Rust build or Rust runtime fault test was run. Go `TestAppendReopenServesFrame` passed using Go 1.25.3 and external caches; this is a module test, not PostgreSQL integration, power loss or consensus validation.

For Q1–Q10 this illustrates payload replication outside PG, but not a usable persistent Raft substrate. For Q15 it lacks trusted install/recovery. For Q16/Q17 it provides no SQL commit/visibility barrier. The useful engineering lessons are negative boundaries: archive ACK is not SQL ACK; applied cursor must follow successful effect; follower match must refer to the proven prefix; synthetic FPI and LSN formats cannot stand in for native WAL recovery.

Deep-pass addition: Go Wal.Append uses temp/file sync/rename/directory sync before ACK; `TestAppendReopenServesFrame` was executed and passed. This is a separate storage path, not proof of Raft or SQL quorum. [Trace and limits](architecture-analysis.md).

## Source/license boundary

- `jianshangquan/quan-postgres-db`: public source; license evidence: no root license file identified; permission/terms not established.
