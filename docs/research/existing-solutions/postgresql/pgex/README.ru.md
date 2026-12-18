# szuwgh/pgex

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`c9c82776194da0b2db028e448f48c1c91734fd0f`](https://github.com/szuwgh/pgex/tree/c9c82776194da0b2db028e448f48c1c91734fd0f). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/szuwgh--pgex`. Исходники проекта не изменялись.

## На pinned commit реализации нет
Tracked tree содержит README, license, gitignore. README — одна фраза «A distributed postgresql with raft and extensions». [Всё описание](https://github.com/szuwgh/pgex/blob/c9c82776194da0b2db028e448f48c1c91734fd0f/README.md#L1-L2). Build manifest, executable, Raft protocol/storage/apply и PG integration source отсутствуют.

Это placeholder, не доказательство работающего или ошибочного consensus. Payload/log topology, durability, failover, membership, snapshots, клиент, Q1–Q20 **неизвестны**, не подразумеваются библиотекой. Checkout сохранён, build/test невозможны. Вернуться при публикации реализации; пока исключить из сравнения архитектур.

## Доступность и лицензия

- `szuwgh/pgex`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/szuwgh/pgex/blob/c9c82776194da0b2db028e448f48c1c91734fd0f/LICENSE).
