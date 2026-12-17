# Separate follower bootstrap from leader authority

**Proposed for new or lagging followers (Q15).**

For [Q15](../recovery/follower-bootstrap.md), prefer replay from compatible local state when a continuous WAL path exists and catch-up is economical.
Otherwise stage a verified physical image from a repository, qualified standby or primary. Use incremental transfer only with a valid backup chain.
The donor supplies data. The consensus protocol determines which history and membership the recipient may install.

## Why

PostgreSQL can [stream through a standby or use archived WAL](../recovery/follower-bootstrap.md#2-find-the-first-missing-byte).
A [full recoverable image](../recovery/follower-bootstrap.md#3-how-to-bridge-a-gap) need not require a full transfer from the leader.
An online backup is not a Raft snapshot until its [recovery interval and included history](../recovery/follower-bootstrap.md#4-what-the-backup-actually-covers) are verified.

## Conditions for acceptance

- Prove that the installed image and retained suffix form one committed history under both normal operation and donor failure.
- Preserve the recipient's durable vote and identity across interrupted installation. Separate learner progress from voter admission.
- Validate the [failure cases and cost model](../recovery/follower-bootstrap.md#7-failure-tests-and-costs) before selecting retention limits or donor priorities.

[The rejoin policy](former-primary-rejoin.md) still governs divergent former primaries. This proposal supplies its rebuild path.
It does not select a WAL representation or require a new snapshot format.
