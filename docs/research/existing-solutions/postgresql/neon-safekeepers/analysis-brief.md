# Neon Safekeepers: seven short answers

English | [Русский](analysis-brief.ru.md)

Compute generates PostgreSQL WAL. A separate safekeeper quorum confirms its durable prefix. A page server ingests the committed stream. This is a Paxos-derived analogue in the [six-question framework](../analysis-questions.md).

1. **[WAL and barriers](architecture-analysis.md#1-wal-head-commit-and-apply).** Append carries WAL bytes. Flush reports a complete record boundary. A term-qualified majority sets commit; the page server ingests through the serving safekeeper's commit LSN. Compute's local flush can run ahead. Losing safekeepers can truncate bytes; this does not repair compute pages.
2. **[Primary change](architecture-analysis.md#2-primary-change-and-clients).** Hosted Neon retains the endpoint and replaces compute. The client or pool reconnects. An open transaction and session state do not move. A lost commit reply requires an application outcome check.
3. **[Initial copy](architecture-analysis.md#3-initial-state-and-catch-up).** A primary selects a safe LSN and requests a page-server base backup. An empty safekeeper installs a donor timeline, then catches up from the common history boundary.
4. **[Live membership](architecture-analysis.md#4-membership-change).** The controller drives old, joint, and final generations. Joint elections and commits require a majority of each set. Catch-up gates finalization; a successful copy alone grants no vote.
5. **[Replication](architecture-analysis.md#5-transport-and-operating-modes).** Custom WAL push runs over PostgreSQL COPY framing. Native SyncRep waits on synthetic quorum feedback. A read-only replica can use physical receive/replay from safekeepers. The direct page-server test path has no safekeeper quorum.
6. **[Log unit](architecture-analysis.md#6-consensus-payload-and-application).** The agreed object is a physical WAL prefix with term history. An append can carry multiple records, a partial record, or no payload. PostgreSQL generates WAL; safekeepers store bytes; the page server materializes versioned data.
7. **[Adoption](adoption.md).** The local demo has one voter. Test three durable voters and recover the order on fresh compute. For hosted Neon, copy stock PostgreSQL data with `pg_dump` and `pg_restore`, then switch the client address.
