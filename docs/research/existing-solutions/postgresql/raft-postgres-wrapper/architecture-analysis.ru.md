# tarunannapareddy/raft-postgres-wrapper: Архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; source pin `3977d25f93559bf5e33a0ff994dfed72670bda93`. Граница: source trace; не сертификация продукта.

Flask передаёт HTTP calls в in-memory Node; timer/heartbeat threads меняют role/term. handle_put ставит payload, асинхронно посылает log и ждёт boolean confirmations. spread_update засчитывает любой truthy response без term/success. Durable votedFor, predecessor check, stable log и current-term commit test отсутствуют. HTTP rejection stale leader может считаться quorum; после ожидания role не перепроверяется.

commit повышает commitIdx и добавляет staged в log до DAO. Только LEADER вызывает CartDAO; follower меняет volatile progress без PG rows. Поэтому successful broadcast не является replicated PG FSM. При DAO exception progress уже повышен, staged не очищен. При COMMIT и потерянном HTTP reply повтор create_cart не имеет durable request/result identity. Local psycopg2 transactions не сохраняют Node term/log/commitIdx.

Restart создаёт пустую protocol memory. Catch-up посылает лишь последний payload, не suffix/database snapshot. Static peers без durable reconfiguration. handle_get читает отдельный DB map без authority-checked PG snapshot. Native WAL/2PC/promotion/rewind/sessions вне wrapper. All-node restart/новый leader не восстанавливают общую application history из protocol memory. Это граница прототипа, не production PostgreSQL.

## Состояние, отказы и восстановление

| Состояние | Владелец / хранилище | Изменение и durability | Recovery / snapshot / допустимая регрессия |
| --- | --- | --- | --- |
| term / role / log / commitIdx / staged | Python Node memory; heartbeat/timer threads | Field/list mutations; commit повышает log/cursor до DAO | Сброс при reconstruction процесса; durable vote/log/snapshot нет |
| Confirmation array / peers | Список handle_put; configured fellow addresses | Любой truthy HTTP response ставит boolean без term/success validation | Только память запроса; durable membership/matched-prefix evidence нет |
| Cart rows | Leader-only CartDAO/psycopg2 PostgreSQL | Native local SQL transaction; follower commit не вызывает DAO | PG rows сохраняются независимо от Node reset; replicated FSM restore нет |
| Client result / request identity | Только function return; durable request ledger нет | DAO exception после protocol progress; lost reply оставляет unknown outcome | Saved-result snapshot/dedup нет; create_cart retry может повторить effect |

В таблице названы реально прослеженные состояния; отсутствующие и недоступные механизмы не заменены предположением о штатном recovery.

## Протокол и граница PostgreSQL

Figure2 stable term/vote/log, §5.4.2 current-term commitment, §6 membership, §7 полный snapshot и §8 reads/retries — независимые обязательства. Трасса различает установленный порядок callbacks и отсутствующие/недоступные механизмы. Выбор библиотеки не доказывает adapter; local SQL COMMIT не удостоверяет remote quorum. Проверены указанные выше command/storage/worker/lifecycle APIs. Каждый native WAL/buffer/checkpoint/MVCC/ProcArray/streaming/recovery механизм независимо не аудирован; fork-specific behavior устанавливается отдельно. Callback completion не приравнивается к native SQL visibility.

## Покрытие механизмов

| Требование | Реализация / error-restart boundary | Статус доказательства |
| --- | --- | --- |
| durable vote/log | memory only; reset on restart | отсутствует |
| matching/quorum | truthy HTTP count no success/term validation | отсутствует |
| replicated effect | DAO only leader; progress before effect | отсутствует |
| §7/§8 | no full catchup, snapshot or durable request/result | отсутствует |

Статусы относятся к указанным путям, не к сертификации продукта. Непроверенные зависимости не объявляются доказанными.

## Ответы для PGiraffe

| Q | Результат |
| --- | --- |
| Q1 | Native WAL headers не меняются; представление command/control. |
| Q2 | API indexes, не record-end LSN. |
| Q3 | Protocol term отдельно от timeline; mapping promotion отсутствует. |
| Q4 | Конкретные stores/durability описаны выше. |
| Q5 | Границы command/decision, не native WAL records. |
| Q6 | Native term-start WAL record нет; library/no-op отдельно. |
| Q7 | Native consensus resource manager не установлен. |
| Q8 | Term-to-native-WAL map не предоставлен. |
| Q9 | Границы snapshot/config выше; native checkpoint certificate нет. |
| Q10 | Prefix identity — protocol entry, не (term,endLSN). |
| Q11 | Native divergent-primary rewind policy в этом пути нет. |
| Q12 | Native speculative WAL admission bound не предоставлен. |
| Q13 | Rewind/rebuild не измерены. |
| Q14 | Command apply не решает native speculative-page persistence. |
| Q15 | Полный data install отсутствует/недоступен, как указано выше. |
| Q16 | Effect/progress связаны только в явно разобранном пути; MVCC отдельно. |
| Q17 | Native ReadIndex-to-MVCC snapshot contract не установлен. |
| Q18 | Native publication-gap mechanism не установлен. |
| Q19 | Standby lock/read-wait protocol не предоставлен. |
| Q20 | Native inherited-WAL-suffix certification не предоставлена. |

## Закреплённые доказательства

- [node.py:12–25](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L12-L25)
- [node.py:60–101](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L60-L101)
- [node.py:117–129](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L117-L129)
- [node.py:234–301](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/node.py#L234-L301)
- [CartDAO.py:23–32](https://github.com/tarunannapareddy/raft-postgres-wrapper/blob/3977d25f93559bf5e33a0ff994dfed72670bda93/CartDAO.py#L23-L32)

## Проверки и остаток

В этом проходе для данного specimen не запускались end-to-end PG/Raft cluster, power-loss, SQL failover или membership fault tests. Source search включал built objects и обе стороны интерфейсов выше. Отсутствие связанного пути — ограниченный отрицательный результат, не полный аудит реализации. Остаток: выполнить доступные рабочие пути на точных dependencies; недоступные engine components нельзя восстановить по именам вызовов.


## Выполненный source harness

AST извлёк реальные commit/spread_update без import-time timers. Fake transport/DAO различают три случая: truthy rejection засчитан; follower продвинул log без DAO, leader вызвал DAO; exception DAO оставила повышенный cursor/log. [Harness](experiments/wrapper_harness.py), [вывод](experiments/wrapper-result.txt). Это source-level execution с doubles, не настоящий HTTP/PG cluster.


## Окна crash/error

Source-derived schedules; это не выполненные fault tests.

| Граница | Устойчивое/volatile состояние | Recovery / свойство |
| --- | --- | --- |
| HTTP rejection → confirmation count | truthy response без validation | majority-shaped count не доказывает durable prefix |
| progress advance → DAO exception | log/commitIdx уже изменены | commit не откатывает protocol state |
| DAO COMMIT → HTTP reply lost | SQL effect может сохраниться, protocol volatile | create_cart retry может повторить effect; durable identity нет |

Воспроизведение: `python3 experiments/wrapper_harness.py --source /path/to/raft-postgres-wrapper`. Harness проверяет SHA-256 исходного `node.py` до извлечения методов; установленный пакет не подставляется.
