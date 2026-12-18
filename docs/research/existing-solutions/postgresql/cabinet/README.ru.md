# gengruizhang/cabinet

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`adc4bfea9b120b11f787dd05ae6fe7c35de0113e`](https://github.com/gengruizhang/cabinet/tree/adc4bfea9b120b11f787dd05ae6fe7c35de0113e). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/gengruizhang--cabinet`. Исходники проекта не изменялись.

## Weighted-consensus benchmark, не стандартный Raft-for-PG
Cabinet — другой dynamically weighted protocol. Leader раздаёт benchmark operations, followers выполняют TPCC/Mongo/plain-message work и отвечают; leader считает weighted replies и двигает benchmark commit counter. [Leader](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/consensus.go#L49-L142), [service](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/service.go#L44-L68). PG — application/TPCC driver dependency, не physical WAL consensus. Независимые SQL-транзакции могут завершиться до quorum counter.

Native commit hook, WAL term/index map, durable vote/log/recovery и SQL replay/visibility gate на этом benchmark path не установлены. Weighted quorum нельзя доказывать подстановкой counts в unweighted §6 Raft; нужны собственные intersection/reconfiguration proofs. Membership/snapshots/fencing/unknown COMMIT/retry/linearizable reads не следуют из performance reply collection.

Bounded source review без benchmark/scripts/DB workloads. Это **смежный research protocol**, не standard Raft/PG HA product. Q4/Q8–Q10/Q13–Q17: полезное различие execute-and-count и durable-log agreement; protocol proof/benchmark validity отдельно.

## Доступность и лицензия

- `gengruizhang/cabinet`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/gengruizhang/cabinet/blob/adc4bfea9b120b11f787dd05ae6fe7c35de0113e/LICENSE).
