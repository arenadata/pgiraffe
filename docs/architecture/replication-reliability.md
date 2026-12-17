# PostgreSQL replication reliability: promotion during an archive outage

## 1. Overview

[The survey](../research/existing-solutions/consensus-comparison.md) compares physical WAL implementations, failover managers and consensus protocols.

In [Borodin's incident report](#2-why-promotion-waited), availability-zone power failures delayed promotion **after the cluster manager selected a primary**.
The archive command for `00000024.history` had a 60-second timeout. This was not a local failover benchmark.
PostgreSQL still consulted the WAL archive to choose a timeline ID and copy the parent history.
The [proposed interface](#3-what-the-patch-changes) lets a coordinator supply the ID and PostgreSQL use local history.

[Raft](#4-what-raft-can-protect) can protect either the coordinator's decisions or the database log itself.
The first design can prevent duplicate IDs. The second can also protect acknowledged commits under stricter conditions.
Neither design automatically removes an archive call. Compare [alternatives](#5-alternatives) against the same [failure cases](#6-research-tests).
See the [glossary](../../GLOSSARY.md), [agreed research scope](#7-agreed-research-scope) and [WAL feasibility check](#8-can-wal-serve-as-the-raft-log).

**Sources:** [Borodin's thread](https://www.postgresql.org/message-id/flat/361DBC59-A034-48E3-AA97-057B9D666577%40yandex-team.ru), [Osipov's proposal](https://www.postgresql.org/message-id/Z_1Cq7JvabsFYjQo@ark).

## 2. Why promotion waited

After availability-zone power failures, Borodin found that promotion accounted for most of the read-only interval.
The reported `wal-fetch` command had a 60-second timeout for `00000024.history` (timeline 36).
This was a command setting, not a measured failover time.

PostgreSQL 18.0 selects a new ID in [xlog.c:5990](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5990-L5990):

```c
newTLI = findNewestTimeLine(recoveryTargetTLI) + 1;
```

[timeline.c:222–280](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L222-L280) probes successive history files. An unavailable archive and an absent file can look identical after a failed restore and local miss.
Then [xlog.c:6021–6023](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L6021-L6023) calls [writeTimeLineHistory()](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L304-L337), which can fetch the parent's history again.

There is a separate race. Suppose two standbys see timeline 35 and neither sees history 36.
Both can choose 36 before either publishes its file. Even a fast archive does not make the check and reservation atomic.
The [UUID proposal](https://www.postgresql.org/message-id/5407e386-3d61-4712-99af-9d0b29fab3b2@gmail.com) would detect distinct branches with the same ID. It would not select the valid primary.

**Sources:** [Incident report](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577@yandex-team.ru), PostgreSQL 18.0 [timeline selection](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xlog.c#L5990-L5990), [history lookup](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L222-L280), [parent history](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/timeline.c#L304-L337), [Kindahl's reply](https://www.postgresql.org/message-id/5407e386-3d61-4712-99af-9d0b29fab3b2@gmail.com).

## 3. What the patch changes

Borodin's [v1 draft, lines 65–109](https://www.postgresql.org/message-id/attachment/206750/v1-0001-Allow-an-externally-allocated-timeline-ID-in-pg_p.patch) permits this example. PostgreSQL 18.0 does not support this interface.

```sql
SELECT pg_promote(true, 60, new_timeline => 36);
```

The explicit path checks the ID locally and skips the search in [section 2](#2-why-promotion-waited).
It requires local parent history except for timeline 1. The [v1 patch, lines 295–312](https://www.postgresql.org/message-id/attachment/206750/v1-0001-Allow-an-externally-allocated-timeline-ID-in-pg_p.patch) also skips the second archive lookup when history restoration is disabled.

The coordinator must preserve the highest reserved ID across restarts and account for every promotion.
If promotion fails after reservation, it must retire that ID. A client timeout does not cancel the request.
If 36 has no history and 37 succeeds, archive-only recovery with `latest` can miss 37.
The draft requires an explicit target to cross that gap.

An active `restore_command` can still delay promotion. PostgreSQL still replays available WAL.
The patch neither fences the previous primary nor checks that the candidate has every acknowledged commit.

**Sources:** [Draft and open questions](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577@yandex-team.ru), [v1 patch, lines 295–370](https://www.postgresql.org/message-id/attachment/206750/v1-0001-Allow-an-externally-allocated-timeline-ID-in-pg_p.patch).

## 4. What Raft can protect

**Design A: replicate promotion decisions.** A Raft-backed distributed configuration store can commit a reservation with the candidate identity and promotion request ID.
Issue the promotion only after the reservation commits. On retry, reconcile the original request before authorizing another attempt.
This design uses [the explicit interface](#3-what-the-patch-changes). Its replicated log contains decisions, not PostgreSQL transactions.

Sokolov suggested matching the timeline to the Raft term. A term belongs to an election in one Raft group.
A shared configuration store can keep the same leader through many PostgreSQL promotions.
Its term alone cannot supply unique IDs. A per-database counter in the replicated state avoids this mismatch.

**Design B: replicate the database log.** Consider three fixed voters A, B and C.
A replicates a current-term commit record durably to B, then acknowledges the transaction. C lacks the record.
If A fails, C needs B's vote. With both logs in the same last term, B rejects C's shorter log.
B can win with C's vote. A alone cannot commit new entries.

The example depends on Raft's election rule ([raft.tla:285–290](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L285-L290)):

```tla
LET logOk == \/ m.mlastLogTerm > LastTerm(log[i])
             \/ /\ m.mlastLogTerm = LastTerm(log[i])
                /\ m.mlastLogIndex >= Len(log[i])
```

The leader advances the commit index by counting a majority for a current-term entry ([raft.tla:259–275](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L259-L275)).
That also commits the preceding prefix. Without a majority, new commits stop.

**Integration requirements, not claims about the proposal:** PostgreSQL must make these rules govern WAL durability, transaction visibility and client success.
It must also reconcile divergent WAL and any data pages that already reflect it.
Giving A and B unique timeline IDs does not prevent both from accepting local writes.
An election alone cannot revoke existing client connections.

**Sources:** [Built-in Raft discussion, including Sokolov's 17 April reply](https://www.postgresql.org/message-id/flat/Z_1Cq7JvabsFYjQo%40ark), Raft specification: [quorum](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L99-L102), [winning votes](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L231-L231), [commit index](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L259-L275), [vote eligibility](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L285-L290), [log matching](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L328-L354).

## 5. Alternatives

For the reported delay, compare the [explicit-ID patch](#3-what-the-patch-changes) with the existing archive path using the same failover manager.
For uncoordinated promotion, test UUID checks separately. Detection can complement coordinated allocation.

For [database safety](#4-what-raft-can-protect), use PostgreSQL synchronous replication, Patroni quorum mode and fencing as the comparison baseline.
This keeps consensus outside the PostgreSQL WAL path.

Consider this fixed PostgreSQL configuration:

```conf
synchronous_commit = on
synchronous_standby_names = 'ANY 1 (b, c)'
```

If B confirms a durable flush and C lags, A can acknowledge the commit.
Promoting C without checking B can lose that transaction. PostgreSQL does not elect a successor.
Patroni quorum mode coordinates voter changes and WAL position checks so the election includes evidence from the last successful write set.
This assumes a common WAL history. Fencing must still prevent A from serving writes after failover.

For the baseline, require `synchronous_mode_strict: true` and prohibit transactions from bypassing synchronous replication.
Strict mode prevents fallback to zero synchronous standbys. It does not preserve every configured copy count.
If no synchronous standby can respond, synchronous commits wait.
Test visibility separately: cancellation during a replication wait can leave changes visible locally that disappear after failover.

**Sources:** [Borodin](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577@yandex-team.ru), [Kindahl](https://www.postgresql.org/message-id/5407e386-3d61-4712-99af-9d0b29fab3b2@gmail.com), PostgreSQL [commit settings](https://www.postgresql.org/docs/current/runtime-config-wal.html) and [failover](https://www.postgresql.org/docs/current/warm-standby-failover.html), Patroni [replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html) and [watchdog](https://patroni.readthedocs.io/en/latest/watchdog.html).

## 6. Research tests

These are proposed experiments. No benchmark results are available from this study.

| Failure | What to measure |
| --- | --- |
| Archive inaccessible, required WAL and parent history local | Time from promotion request to first successful write. Count history fetches separately from WAL fetches. |
| Primary isolated with one client still connected | Record successful commits on both sides. Check each acknowledged transaction after recovery. |
| Coordinator restarts after reserving 36 | Check for ID reuse. Restore through 37 from the archive with `latest` and with an explicit target. |
| Candidate lacks the last acknowledged transaction | Check whether promotion waits, rejects the candidate, or loses the transaction. |

Record failure detection, election, promotion and client reconnection separately. This isolates the delay in [section 2](#2-why-promotion-waited).

**Sources:** Test cases derived from [the draft's failure cases](https://www.postgresql.org/message-id/361DBC59-A034-48E3-AA97-057B9D666577@yandex-team.ru) and [Raft's election rules](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L285-L290).

## 7. Agreed research scope

Require zero loss of acknowledged commits, prevention of split-brain and automatic failover.
Measure failover latency separately from safety.

Start with three PostgreSQL nodes, one per availability zone. Test crashes, network partitions, archive outages and former-primary recovery.
Compare built-in Raft with smaller PostgreSQL core changes and the external baseline in [section 5](#5-alternatives).

Follow [Raft's commit rule](#4-what-raft-can-protect) during partitions. In a 2–1 split, only the pair can commit new writes.
If all three nodes lose contact, none can commit new writes. A former leader can still receive requests.
Immediate demotion is not a Raft guarantee. With [etcd's `CheckQuorum`](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L224-L226), the leader [steps down](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1281-L1285) after an election timeout without an active quorum.

Require quorum commitment before other transactions can see changes, including on the primary.
The originating transaction must still see its own writes. Test this rule separately from client acknowledgement.

Investigate a built-in design that requires neither Patroni nor an external consensus store.
Preserve physical WAL replication, point-in-time recovery, backups, SQL semantics and existing client protocols.
Document the compatibility costs of internal changes.

Investigate a [ReadIndex](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/node.go#L219-L224) check for primary reads. Confirm leadership and apply the required committed prefix before taking a new snapshot.
Preserve existing transaction snapshots. Allow explicitly stale reads on replicas.
Compare joint consensus with one-voter-at-a-time membership changes. Aim to keep writes available during planned changes.
Investigate [physical WAL as the Raft log](#8-can-wal-serve-as-the-raft-log) before considering a second replicated log.
See the [canonical Raft to PostgreSQL mapping](raft-state-mapping.md) for node state, WAL positions, messages and snapshot metadata.

Target upstream PostgreSQL. Minimize changes to core and preserve existing behavior when Raft is disabled.
Use [BiHA](../research/existing-solutions/biha.md), [Neon](../research/existing-solutions/neon.md) and [PolarDB](../research/existing-solutions/polardb.md) as the three implementation references throughout the study.
Use conventional synchronous replication as the performance baseline. Compare throughput, commit latency, WAL volume, recovery time and resource use.
Follow [Stop and rewind a divergent former primary](../decisions/former-primary-rejoin.md) under the [recovery constraints](#8-can-wal-serve-as-the-raft-log).

See [Q1–Q20](../open-questions.md) for design choices, alternatives and unresolved tests.

After architecture research and before implementation, extend the Raft TLA+ specification with PostgreSQL WAL, transaction visibility and crash recovery.
Use TLC to check three-node failure scenarios for lost acknowledged commits, conflicting committed histories and premature visibility.
Record model bounds, assumptions and counterexamples. A successful bounded check does not verify the C implementation.

**Sources:** [Raft commitment](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L259-L275); [TLA+ and TLC](https://lamport.azurewebsites.net/tla/tla.html); etcd [raft.go:224–226](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L224-L226) and [raft.go:1281–1285](https://github.com/etcd-io/raft/blob/2acdff9d79e3242acdf7ed1e9a556e1f7f5024e8/raft.go#L1281-L1285).

## 8. Can WAL serve as the Raft log?

**First finding:** Waiting longer for synchronous replication alone cannot make a divergent database safe to reuse.
Two separate mechanisms matter.

**Visibility.** The [commit path](../research/postgresql-internals/commit-replication.md#4-what-postgresql-does-at-commit) separates local commit status from SQL visibility.
Test cancellation, disconnect and restart before quorum confirmation against the [visibility requirement](#7-agreed-research-scope).

**Physical state.** Before writing a permanent buffer, PostgreSQL enforces the local WAL rule ([bufmgr.c:4347–4352](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4347-L4352)):

```c
if (buf_state & BM_PERMANENT)
	XLogFlush(recptr);
```

Raft can discard a conflicting uncommitted suffix ([raft.tla:375–384](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L375-L384)).
Suppose A writes a page after flushing its WAL locally. B and C elect a new leader without that WAL.
Removing A's conflicting WAL cannot by itself restore the earlier page contents.

**Decision:** [The rejoin policy](../decisions/former-primary-rejoin.md) selects offline rewind with a rebuild fallback. Verify that a restarted A cannot expose divergent state before reconciliation.
Q14 evaluates preventing divergent writes as a future optimization. Test whether eviction or checkpoints stall during quorum loss.

**`pg_rewind` compatibility is mandatory.** The first study may defer new hooks or other tool changes.
PostgreSQL 18.0 [skips rewind when the timeline IDs match](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L367-L378).
If two consensus terms produce divergent pages under one timeline ID, the tool cannot detect that fork from the term change alone.
With different IDs, it [compares both timeline histories](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L385-L398).
It [scans target WAL from the last checkpoint before the fork](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/pg_rewind.c#L462-L489) to identify changed blocks.
After repair, recovery needs source WAL from that checkpoint.

Each design must explain how it preserves or retrieves both histories and the required WAL before replacing a divergent suffix.
If the design stores Raft term or vote state separately, specify how repair preserves the target's identity and durable voting state.
For example, PostgreSQL 18.0 [copies ordinary non-relation files in full](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/filemap.c#L801-L809).
The standard [exclusion rule removes matching target files](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/bin/pg_rewind/filemap.c#L715-L724).
Neither rule preserves a voter file in the data directory. Compare storage outside the copied tree with an explicit preserve-target rule.
Test a crash during rewind. On restart, the target must neither assume the source's voter identity nor forget a vote already cast.
Document each required tool change, its purpose and the safe rejoin procedure without it. No specific hook is confirmed yet.
Until repair is safe, keep the divergent node out of service and evaluate a fresh base backup as the fallback.

**Sources:** PostgreSQL 18 [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html), PostgreSQL 18.0 [commit wait](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L1502-L1557), [transaction completion](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/access/transam/xact.c#L2365-L2389), [cancellation](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/replication/syncrep.c#L317-L323), [buffer flush](https://github.com/postgres/postgres/blob/3d6a828938a5fa0444275d3d2f67b64ec3199eb7/src/backend/storage/buffer/bufmgr.c#L4347-L4352), [Raft conflict resolution](https://github.com/ongardie/raft.tla/blob/6ecbdbcf1bcde2910367cdfd67f31b0bae447ddd/raft.tla#L375-L384).
