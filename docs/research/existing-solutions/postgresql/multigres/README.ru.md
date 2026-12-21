# multigres/multigres


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`9d4119805b83ca98ad7128441293a1366c312ce9`](https://github.com/multigres/multigres/tree/9d4119805b83ca98ad7128441293a1366c312ce9). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/multigres--multigres`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Прослежены собственный Both→proposal→decision→Incoming автомат, recovery точного pending proposal, durable promises и serving gate. Неподдержанные policy/cohort changes отвергаются. Go1.26.2 policy/transition tests прошли; distributed PG failover не запускался. Это собственный протокол, не Figure2 Raft log.

## Custom WAL-backed authority/rule protocol, не Figure 2 Raft
Multiorch recruits poolers для revocation outgoing rule, вычисляет eligible leader и запускает rule change. Poolers сохраняют term-revocation promises вне БД, PG хранит decision/proposal rows и физически реплицирует их. Это **native WAL + durable promises + quorum rule metadata**, не Raft log каждого SQL. [Coordinator](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multiorch/consensus/coordinator.go#L99-L156), [promises](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/promise_storage.go#L30-L71).

Atomic publication синхронизирует temp file, rename, каталог. Rule state различает decision/outstanding proposal; stuck proposal сначала завершается под нужной outgoing/incoming durability policy. [Atomic write](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/tools/fileutil/atomic.go#L87-L123), [representation](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/common/consensus/compare.go#L119-L132), [propagation](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/consensus/rule_store.go#L701-L765). Это собственная consensus view/rule transition machine, её нельзя объявлять корректным Raft по похожим терминам.

Promotion оптимистично записывает desired authority, затем `DoUpdateRule` должен завершиться до PRIMARY/SERVING для gateway. Durability gate — PG rule write с sync standby ACK. [Serving gate](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/go/services/multipooler/internal/manager/rpc_consensus.go#L628-L678). Promise file и PG rule transaction имеют разные crash/replay timelines: нужен совместный recovery proof; общая SQL quorum-before-local-visibility из них не следует. Cohort/durability transition не устанавливает PGDATA snapshot. Rewind readiness/routing generation — явные metadata, не client dedup.


## Доступность и лицензия

- `multigres/multigres`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/multigres/multigres/blob/9d4119805b83ca98ad7128441293a1366c312ce9/LICENSE).
