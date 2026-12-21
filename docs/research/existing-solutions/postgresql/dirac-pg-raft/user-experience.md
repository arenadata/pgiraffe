# User experience

English | [Русский](user-experience.ru.md)

**Purpose.** Examine how applications and end users interact with dirac/pg-raft, from connecting and executing SQL to failover behavior and resuming work.

**Scope.** Drivers and connection endpoints, transactions and session state, errors and reconnection, unknown COMMIT outcomes and safe retries. For each scenario, record application actions, automatic system actions, the outcome, limitations and supporting sources.

**Assessment for PGiraffe.** How closely the cluster behaves like a single PostgreSQL instance: compatibility, predictability and the additional knowledge and application logic required. Identify advantages and disadvantages against our [product principles, §1](../../../../project-principles.md).

**Status:** outline for scenario analysis.

Related document: [deployment and administration experience](admin-experience.md).
