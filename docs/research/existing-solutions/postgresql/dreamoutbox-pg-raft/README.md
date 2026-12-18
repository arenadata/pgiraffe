# dreamoutbox/postgresql-raft-extension

English | [Русский](README.ru.md)

**Deep qualification 2026-12-18:** the synthetic empty AppendEntries harness proves receiver behavior; native sender reachability and acknowledged SQL loss were not established. Storage/error/rejoin/config paths are traced separately. [Sender and publication boundary](architecture-analysis.md).

**Deep analysis:** [architecture, failures and recovery](architecture-analysis.md).

**Basis:** source review, 2026-12-17; [`0e0731eabe2f772bdf086367491f5bf04bccf6d2`](https://github.com/dreamoutbox/postgresql-raft-extension/tree/0e0731eabe2f772bdf086367491f5bf04bccf6d2). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/dreamoutbox--postgresql-raft-extension`. No upstream files changed.

## Finding
PG18 PGXS/background-worker extension: a custom C Raft log commits `SET_PRIMARY(node,term)`, then reconciles PostgreSQL roles. SQL/WAL use native physical replication, optionally quorum-synchronous. **Two distinct histories:** file-backed control entries in `meta.dat/log.dat` (durability is conditional on the error paths below); physical WAL and timelines managed by PostgreSQL. Focused source review plus standalone core tests, not a PG cluster audit.

## Real path and protocol
The PGXS object list includes core, glue, storage, transport, worker, fencing and PG actions. Core invokes the self-vote persistence callback before RPCs (its return is ignored); vote freshness is lexicographic; leader commitment checks the term of the exact candidate index, matching §5.4.2. Applied control commands set the committed primary; promotion is allowed only after `PRIMARY(self,term)` commits. [Election](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L298-L335), [votes](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L610-L633), [commit](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L390-L417), [apply](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L274-L300), [promotion guard](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L638-L710).

Vote eligibility additionally compares WAL timeline/position: in quorum mode it includes received-and-flushed WAL even when replay lags. However higher numeric timeline always wins, and an existing primary wins against a standby on the same timeline regardless of LSN. Neither is a general ancestry proof. [Local position](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L302-L340), [eligibility](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/wal_position.c#L1-L24).

## Durability and reproduced boundary failures
Storage fsyncs temporary files and renames them, but ignores directory-fsync failure. More seriously, the core **discards the boolean persistence results**; corrupt/load-failed state is logged and replaced by term 0/empty log. [Storage](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/storage.c#L94-L158), [ignored callbacks](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L166-L178), [restore](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L464-L478). Figure 2 requires durable state before replies; a disk error followed by restart can erase an already granted vote or acknowledged entry.

Follower AppendEntries caps commitment and reports `match_index` using its **whole local tail**, rather than the prefix matched by that request. An empty request matching index 1 can report/apply its divergent local index 2 before replacement arrives. [Path](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_core.c#L732-L782). This affects the control log itself, independently of PostgreSQL.

**Executed:** upstream standalone `raft_core_test` passed. A separate [minimal test](boundary-test.c) reproduced both (1) vote granted after `persist_meta=false`, and (2) empty AppendEntries matching only index 1 reporting/applying local index 2. Built with `cc -Wall -Wextra -Werror -Isrc … src/raft_core.c`; no services, Docker or PostgreSQL were started. [Output](boundary-test.log). This proves the exercised core behavior, not an end-to-end acknowledged SQL loss. The upstream happy-path simulation does not cover these cases.

## PG integration, recovery, clients
Quorum mode configures native `synchronous_commit=on` and synchronous names before promote; configuration failure is only a warning and promotion continues. Session overrides/cancellation remain to be controlled. SQL changes and MVCC publication still occur on the native PG path, not through Raft apply. [Configure/promote](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/pg_actions.c#L170-L246).

Leader lease checks recent AppendEntries ACKs. Loss fences via fast postmaster shutdown by default; optional read-only fencing also terminates existing client backends. Those choices are materially different from just changing a default GUC. Pauses and action failures need testing; the source comment's timing claim is not a proof under arbitrary delays. [Lease](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/raft_glue.c#L653-L675), [fencing](https://github.com/dreamoutbox/postgresql-raft-extension/blob/0e0731eabe2f772bdf086367491f5bf04bccf6d2/src/fence.c#L17-L113). The container rejoin script runs offline rewind with retries, with basebackup fallback. No joint-consensus configuration or InstallSnapshot path was established in the fixed-peer core. Client sockets/transactions do not survive shutdown, and retry deduplication is not supplied.

## PGiraffe relevance / remaining work
Q4/Q8/Q9/Q13–Q17: useful control-before-promotion path and flush-aware candidate measurement. Q1–Q3/Q19 remain PG visibility/read problems. Persistence failures, mismatched-tail ACKs and timeline ancestry are blocking proof obligations before using this code as a safety reference. Next: failing-storage restart, divergent data-history promotion and native sync cancellation tests in an isolated PG18 cluster. Full isolated PG18/PGXS build was not prepared; container integration tests of this extension were not executed.

## Source/license boundary

- `dreamoutbox/postgresql-raft-extension`: public source; license evidence: no root license file identified; permission/terms not established.
