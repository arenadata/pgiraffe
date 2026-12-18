# gengruizhang/cabinet

English | [Русский](README.ru.md)

**Basis:** source review, 2026-12-17; [`adc4bfea9b120b11f787dd05ae6fe7c35de0113e`](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/gengruizhang--cabinet`. No upstream files changed.

## Weighted-consensus benchmark, not standard Raft-for-PG
Cabinet is a distinct dynamically weighted protocol. Leader distributes benchmark operations; followers execute TPCC/Mongo/plain-message work and respond; leader counts weighted responses before advancing a benchmark commit counter. [Leader](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/consensus.go#L49-L142), [service](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/service.go#L44-L68). PostgreSQL appears as an application/TPCC driver dependency, not as physical WAL/consensus integration. Independent SQL transactions can already execute before the benchmark quorum counter advances.

No native PG commit hook, WAL term/index map, durable vote/log/recovery or general SQL replay/visibility gate was established in this benchmark path. Weighted quorum safety cannot be evaluated with Raft's unweighted §6 rules by substituting counts; it requires this protocol's own intersection/reconfiguration proof. Membership, snapshots, fencing, unknown SQL COMMIT/retry and linearizable reads are not supplied by performance reply collection.

Bounded source-path review, no benchmark/scripts/database workloads executed. Keep as an **adjacent research protocol**, not a standard Raft implementation or PG HA product. Q4/Q8–Q10/Q13–Q17: useful for distinguishing execute-and-count from durable-log agreement; deeper protocol proof/benchmark validity is separate.

## Source/license boundary

- `gengruizhang/cabinet`: public source; license evidence: [LICENSE (MIT)](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/LICENSE).
