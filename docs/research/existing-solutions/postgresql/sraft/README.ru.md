# X3no21/SRAFT

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`b06f74bdab0a3a9d6616e1bd26a020a5113490a0`](https://github.com/X3no21/SRAFT/tree/b06f74bdab0a3a9d6616e1bd26a020a5113490a0). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/X3no21--SRAFT`. Исходники проекта не изменялись.

## Решение по scope

Raft-style ESP32 authentication/PUF firmware; PostgreSQL используется monitoring/measurement server как обычная SQLAlchemy logging DB. Firmware consensus не реплицирует её WAL/транзакции. Research protocol отделён от telemetry sink.

[Определяющий source](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/scripts/server/monitoring_server.py#L28-L40). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `X3no21/SRAFT`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/X3no21/SRAFT/blob/b06f74bdab0a3a9d6616e1bd26a020a5113490a0/LICENSE).
