# WeAreFarmGeek/diplomat

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`313f94ff2582c7eb161e2aa775182db10ad14285`](https://github.com/WeAreFarmGeek/diplomat/tree/313f94ff2582c7eb161e2aa775182db10ad14285). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/WeAreFarmGeek--diplomat`. Исходники проекта не изменялись.

## Решение по scope

Ruby HTTP client к Consul operator Raft API. Методы GET configuration/POST transfer-leader не реализуют Raft и PG storage/apply adapter. Consensus Consul внешний. Ruby dependency с Raft API не является PG consensus engine.

[Определяющий source](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/lib/diplomat/raft.rb#L1-L25). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `WeAreFarmGeek/diplomat`: публичные исходники; основание лицензии: [LICENSE (BSD-style)](https://github.com/WeAreFarmGeek/diplomat/blob/313f94ff2582c7eb161e2aa775182db10ad14285/LICENSE).
