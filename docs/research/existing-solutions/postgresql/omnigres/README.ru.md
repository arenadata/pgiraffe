# omnigres/omnigres

[English](README.md) | Русский

**Основание:** разбор исходников, 2026-12-17; [`4f03ed48fdee1f4c7b9bccccf20a643cdae1f371`](https://github.com/omnigres/omnigres/tree/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371). Detached checkout: `~/ARENADATA/research-cache/pgiraffe/omnigres--omnigres`. Исходники проекта не изменялись.

## Публичный Raft module не установлен
Проверены root/extension build discovery, tracked source на Raft/consensus APIs/state. Pinned checkout содержит инфраструктуру PG extensions, но **buildable Raft module/active consensus adapter не найден**. [Build entry](https://github.com/omnigres/omnigres/blob/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371/CMakeLists.txt#L1-L18). Имена dependency вроде release-drafter не protocol evidence.

Нет проверенных payload/durable term/vote/commit/apply/log-to-WAL/membership/snapshot/client paths. Это граница доступной реализации, не утверждение о невозможности построить её на extension infrastructure. Q1–Q20 гипотетического Raft остаются неустановленными.

Bounded source/build check без build/tests/services. Related extension ecosystem candidate. Отдельную/private branch нужно предоставить/закрепить до описания как реализации; скрытый engine не предполагается.

## Доступность и лицензия

- `omnigres/omnigres`: публичные исходники; основание лицензии: [LICENSE (Apache-2.0)](https://github.com/omnigres/omnigres/blob/4f03ed48fdee1f4c7b9bccccf20a643cdae1f371/LICENSE).
