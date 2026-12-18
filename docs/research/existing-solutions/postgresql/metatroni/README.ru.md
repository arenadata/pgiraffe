# sealdb/metatroni


[Подробный архитектурный разбор](architecture-analysis.ru.md): переходы, durability, restart и границы доказательства.

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`46b39a64a23dff843337632d52b87d3cbc078d88`](https://github.com/sealdb/metatroni/tree/46b39a64a23dff843337632d52b87d3cbc078d88). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/sealdb--metatroni`. Исходники проекта не изменялись.

**Обновление 2026-12-18:** Diff установил отсутствие новых quorum_catchup_required/_stricter_sync/catch-up branch. Условный old-ACK-set переход требует собственного readiness proof; отсутствие нового guard само не доказывает потерю данных. PySyncObj floor evidence ограничено версией; fork runtime tests не запускались.

## Семейство Patroni: ограниченный разбор fork
Fork добавляет другие database engines; PG HA сохраняет модель Patroni. Embedded Raft adapter импортирует PySyncObj, задаёт `.journal/.dump`, dynamic membership. [Storage](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/dcs/raft.py#L126-L148). Реплицируется DCS KV/CAS/TTL, не SQL/WAL. Локальный diff с pinned Patroni показал отсутствие новых custom timeout-validation/snapshot-fork additions. Это сравнение файлов, не предположение одинакового ancestry.

PG quorum-sync/demotion/rewind отделены от control consensus. [Quorum entry](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/patroni/ha.py#L931-L955). Общая модель — в [досье Patroni](../patroni-raft/README.ru.md), **но новые исправления нельзя автоматически приписать fork**. Второй data Raft не установлен.

Control log/snapshot защищают DCS, physical WAL/replay/MVCC/native sync — data по HA policy. Voter membership, sync membership и PG clone различны. SQL dedup/read barrier/session continuity из adapter не следуют. Q4/Q8–Q10/Q13–Q17: fork comparison, Q1–Q3/Q19 в общей архитектуре не меняются.

## Доступность и лицензия

- `sealdb/metatroni`: публичные исходники; основание лицензии: [LICENSE (MIT)](https://github.com/sealdb/metatroni/blob/46b39a64a23dff843337632d52b87d3cbc078d88/LICENSE).
