# Reject follower reads on speculative list exhaustion in v1

**Accepted only for the Q17 candidate in v1.** The replay policy remains open.

**Scope:** The [Q17 speculative replay candidate](../architecture/read-index-mvcc.md#8-in-memory-speculative-transaction-list), before benchmarks.
This decision selects an overload policy, not the final replication architecture.

## Decision

Use a fixed memory budget. If the follower cannot track a complete transaction tree, reject new follower reads with a retryable error.
Do not silently drop connections, return an older view, discard required exclusions or reject replicated WAL because the list is full.
If only one reader cannot fit its private snapshot, reject that request. Other protected readers can continue.

## Options considered

| Option | Benefit | Cost | Decision |
| --- | --- | --- | --- |
| Fixed list and explicit read rejection | Predictable memory and a simple failure policy. | Temporary loss of read capacity on that follower. | Use in v1. |
| Resizable list | Can absorb bursts without rejecting reads. | Requires safe growth during concurrent capture, a hard limit and a fallback on allocation failure. It cannot enlarge native snapshot arrays by itself. | Defer until measured demand justifies it. |

Short lists are a hypothesis. Even at low transaction rates, one transaction with many children can exceed the budget.
Delayed publication notices can also fill a small list. Neither case requires sustained high DML throughput.

## Required behavior

Rejecting requests does not itself free the list. A reader can also hold a snapshot or lock after a statement ends.
The following transition is the proposed way to meet the decision and break the [remote-apply cycle](../reviews/commit-replication-recheck.md#q17-a-an-oversized-tree-can-block-both-ends).

1. Before applying an untrackable commit, close follower read admission and invalidate pending captures. Keep receiving and flushing WAL.
   Report durable matching progress separately from completed application. Do not report application for a blocked record.
2. Preserve active views until they finish or cancel conflicting transactions and verify release of their pins and locks.
   Never move a transaction to another node. Keep other consumers of speculative state fenced.
3. If safe retirement frees enough space, resume tracked replay. Otherwise, after draining protected views, invalidate list coverage.
   In this private state, replay the oversized transaction only after matching quorum commitment, without waiting for leader SQL publication.
   Report completed application when redo finishes. Do not claim a readable floor while coverage is invalid.
4. To reopen, pause at a complete, physically consistent cut. Verify matching history, commitment and complete leader publication through that cut.
   Rebuild native recovery tracking and establish a new covered base before admitting reads. A new fresh request still needs its own authority check.
   After a crash, remain closed until the same conditions or verified reconstruction establish coverage.

This transition breaks the wait only if the leader communicates commitment independently of remote application.
It does not resolve [certification of inherited WAL during promotion](../reviews/commit-replication-recheck.md#q17-f-promotion-needs-a-first-publisher).

## Validation and reconsideration

Test exact fit, one child over capacity, a full but drainable list, delayed notices, long readers and restart during each transition.
Require no incomplete snapshots, no false application acknowledgements and recovery of read service after the blocking conditions clear.
Measure peak bytes, child counts, rejected reads, time closed and write latency. Reconsider bounded resizing if real workloads show unacceptable read loss.
