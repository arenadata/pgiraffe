# wienerlabs/cauchy

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`31fea86987c43d23066e3828a7e1dae9f18509a7`](https://github.com/wienerlabs/cauchy/tree/31fea86987c43d23066e3828a7e1dae9f18509a7). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/wienerlabs--cauchy`. Исходники проекта не изменялись.

## Решение по scope

CRDT eventual-convergence system, не leader/quorum Raft FSM. LWW register выбирает timestamp/node ID. PG WAL/consensus adapter в tree/build не найден. Eventual convergence не обеспечивает committed-prefix semantics Raft.

[Определяющий source](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/src/crdt/lww_register.c#L26-L43). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `wienerlabs/cauchy`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/wienerlabs/cauchy/blob/31fea86987c43d23066e3828a7e1dae9f18509a7/LICENSE).
