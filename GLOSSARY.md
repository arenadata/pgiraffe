# PostgreSQL physical failover

These terms distinguish database history from authority to accept writes.

## Language

**Timeline**:
A branch of PostgreSQL write-ahead log (WAL) history.

**Timeline ID (TLI)**:
The number that PostgreSQL uses to identify a timeline within one database system.
Separate promotions can assign the same number to different branches.

**Log sequence number (LSN)**:
A byte position in PostgreSQL WAL. Two branches can contain different records at the same LSN.

**WAL prefix**:
The ordered WAL history up to a specified position on a specified branch.

**Local flush position**:
The end of the WAL that one node has made durable.

**Consensus commit position**:
The end of the WAL prefix that the replication protocol has agreed to preserve.
This prefix can contain changes from SQL transactions that have not committed.

**Replay position**:
The end of the WAL that a recovering node has applied to its database state.

**Raft term**:
An election period with at most one elected leader. A term can end without a leader.

**Voter**:
A replica whose vote counts in elections and whose acknowledgement counts toward log commitment.

**Learner**:
A replica that receives the log but does not count toward a quorum.

**Joint consensus**:
A temporary membership rule that requires a majority of both the old and new voter sets.
A voter in both sets counts toward both majorities.

**Promotion**:
The transition of a standby to a primary.

**Fencing**:
An enforced restriction that prevents a former primary from continuing to serve writes.

**Acknowledged commit**:
A transaction for which the client received a successful commit response.

**Split-brain**:
A condition in which multiple nodes act as independent writable primaries for the same database system.
