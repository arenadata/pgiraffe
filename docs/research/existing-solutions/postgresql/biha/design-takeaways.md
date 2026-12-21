# What pgiraffe can learn from BiHA

English | [Русский](design-takeaways.ru.md)

BiHA is useful for integrated packaging, visible role transitions and recovery procedures. Native streaming is a comparison baseline under the [pgiraffe replication constraint](../../../../project-principles.md#4-architectural-constraint-implement-replication-through-raft).

## 1. Reuse

- Package control and database setup together. Make node identity, vote eligibility, SQL readiness and write admission visible separately.
- Route new connections by write readiness. Specify reconnect, session reset and ambiguous COMMIT behavior in the user contract.
- Keep initial state transfer separate from voting admission. Treat a restored copy as a separate identity until readmission.
- Track the repaired history through catch-up and readmission. Give the operator a clear reason when a node cannot resume.

**Sources:** [BiHA project scope](project-overview.md), [client contract](user-experience.md), [bootstrap and membership](architecture-analysis.md#3-initial-state-and-catch-up).

## 2. Reject for the data path

Do not use native inter-node PostgreSQL streaming or synchronous acknowledgement as pgiraffe's consensus data path. Do not equate election votes, live peer counts or the greatest numerical LSN with commitment of a history. Do not allow reduced remote confirmation to silently weaken a protected COMMIT. A watchdog or proxy route does not establish fresh snapshot authority. Heartbeat trimming is useful for a narrow vendor case; it is not repair for user pages.

For comparison, [Neon](../../neon.md#1-wal-and-durability) separates durable WAL acceptance from [page and SQL visibility](../../neon.md#2-sql-and-page-server-progress). [Open PolarDB X-Paxos](../../polardb.md#2-from-follower-disk-to-committed-wal) ties consensus descriptor acknowledgement to durable WAL and has [specific page-write and visibility checks](../../polardb.md#3-sql-visibility-and-page-writes). These Paxos-derived designs answer different parts of the data barrier problem. Neither replaces a Raft integration proof.

**Sources:** [BiHA WAL boundaries](architecture-analysis.md#1-wal-and-consensus-boundaries), [original three-way comparison](../../biha.md#8-what-to-reuse).

## 3. Resolve before reuse

- Which state survives a worker or server crash before a vote reply? Which timeline and position make a candidate eligible?
- Can an isolated former leader publish new writes or fresh reads while a replacement is write-ready? At which SQL or storage boundaries does fencing apply?
- When does a changed voter or synchronous set become effective on each node? What does restart do with an unfinished change?
- Which data must survive until a new copy closes the gap? What repairs a divergent user suffix if WAL is missing or rewind fails midway?

These are evidence gaps for BiHA and separate design obligations for pgiraffe. [Planned experiments](experiments.md) can test specific schedules. Public vendor interfaces cannot prove the internal ordering by themselves.

**Sources:** [Original study: unverified mechanisms](../../biha.md#acceptance-criteria-for-pgiraffe), [documentary queue](../study-priorities.md#v-parallel-documentary-queue).
