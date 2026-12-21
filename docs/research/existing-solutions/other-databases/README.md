# Raft in other databases and systems with WAL-like logs

English | [Русский](README.ru.md)

A survey of open-source and commercial solutions useful for understanding the relationship between the consensus log, local logging, and storage state.

## Main question

How does the system connect its Raft log to the local WAL or its equivalent: separate logs, a shared log, or separation of payload and metadata?

For each solution, identify the unit of consensus and the boundaries of persistence, commitment, application, and result publication. PostgreSQL-compatible systems belong here if they use their own storage engine; explicitly state how much PostgreSQL code they reuse.

Record related Paxos-based or other protocols as architectural analogues, preserving the distinction between algorithms.

## Solution inventory

The inventory has not yet been populated. Prepare a brief profile for each solution using the [common outline](../README.md), followed by an individual architectural study in a subdirectory.
