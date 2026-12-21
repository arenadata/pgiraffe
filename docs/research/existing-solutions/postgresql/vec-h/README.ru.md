# mageirakos/vec-h

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`a6b62a0e502d11301634ae4b22788db75057a442`](https://github.com/mageirakos/vec-h/tree/a6b62a0e502d11301634ae4b22788db75057a442). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/mageirakos--vec-h`. Исходники проекта не изменялись.

## Решение по scope

Vector-search benchmark artifact. `raft::neighbors` — GPU/ANN RAFT ecosystem cuVS/Faiss, **не алгоритм consensus**. PG/pgvector loading scripts наполняют benchmark. Raft-consensus PG integration не установлена.

[Определяющий source](https://github.com/mageirakos/vec-h/blob/a6b62a0e502d11301634ae4b22788db75057a442/maxvec/src/maximus/indexes/faiss/faiss_index.cpp#L13-L24). Только bounded source/build/call-site проверка, без build/workload/daemon/авторских тестов. Исключение из **PG Raft implementations**, не обвинение в дефекте. Компонент не реализует log/WAL mapping, PG durability/visibility/failover, membership/bootstrap/§8 client guarantees; ответы Q1–Q20 не подразумеваются. Checkout сохранён; пересмотреть при появлении integration source.

## Доступность и лицензия

- `mageirakos/vec-h`: публичные исходники; основание лицензии: root license file не найден; права/условия не установлены.
