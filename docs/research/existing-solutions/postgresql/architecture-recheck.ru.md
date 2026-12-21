# Содержательная перепроверка архитектурных досье

[English](architecture-recheck.md) | Русский

2026-12-18. **Корпус полезен для сравнения конкретных архитектурных приёмов, но не исчерпывает полный жизненный цикл каждой системы.** Углублённый проход существенно улучшил материал; глубина остаётся неравномерной. Остались не только непроведённые тесты, но и непрослеженные цепочки по доступным исходникам.

## Что перепроверено

Все 58 пар досье получили явную оценку:39 пар brief/deep и 19 границ исходников/доступности. Проверяющие сменили семейства проектов относительно авторства. Они читали аргументацию досье и сопоставляли выбранные положительные и отрицательные выводы с закреплённым кодом; координатор сверил общие документы и существенные новые находки. Это не второй построчный аудит всех исходников и не полная литературная сверка перевода. Новый поиск по интернету, обновление версий, полные сборки продуктов и SQL failover campaign не проводились. [Оценка по проектам](architecture-recheck-matrix.ru.md), [машинный реестр доказательств и изменений](architecture-recheck.json).

Отсутствующая функция проекта не означает слабое досье: подтверждённая по коду неактивная сборка может исчерпывающе закрывать именно эту классификацию. Напротив, большой текст и 20 ответов Q не доказывают полноту механизма.

## Ответ на три вопроса о качестве

| Вопрос | Оценка | Что ограничивает результат |
|---|---|---|
| Насколько досье исчерпывающие? | Объект консенсуса, процессы/сборка и независимые хранилища в целом различены. Есть конкретные, полезные цепочки обычного выполнения, ошибок и восстановления. | Physical recovery, согласование поколений snapshot, допуск data members и конкурентные отказы не замкнуты равномерно. Для ряда реализаций ещё нужен разбор доступного кода. |
| Насколько ясно раскрыты критичные функции Raft? | Stable vote/log ACK, predecessor check, current-term commit, применение унаследованного префикса и adapter contracts имеют конкретные примеры и контрпримеры. Другие протоколы отделены. | Некоторые общие таблицы описывали соседний механизм или даже несуществующие log/snapshot. Явные неточности исправлены. Membership/compaction и потребители ошибок библиотек местами разобраны частично. |
| Насколько точно показан стык с native PG? | Сильные цепочки показывают реальные flush/SyncRep feedback, native prepared hooks, SQL-транзакцию effect/progress, reload/readback политики и promote/fence actions. | Перечень WAL/MVCC/checkpoint не заменяет доказанный путь. В отмеченных случаях нужны точные callers ошибок/restart/cancellation и publication/admission, версия PG и граница штатного/изменённого механизма. |

## Полезные архитектурные механизмы, которые стоит сохранить

- **dirac:** независимо записываемая term/payload history, удостоверение текущего term и staged ledger install, отдельно от in-place PGDATA restore и исправления speculative pages.
- **ShardPG:** устойчивые physical ingress/RDL evidence, native prepared verdicts и восстановление baseline через OPEN→END_SEEN→checkpoint/COMPLETE. Ограничения transport/fork/concurrency должны оставаться явными.
- **Patroni, pg-ha и Multigres:** реальные машины переходов sync policy, reload/catch-up либо outgoing/Both/incoming и восстановление незавершённых состояний. Это полезные положительные механизмы, а не только списки дефектов.
- **pg_broker:** ограниченный broker effect, membership, applied LogId и результат в одной native PG transaction; отсутствующий distributed runtime — отдельная граница.
- **ClusterGuard:** реальный control-read barrier и fence→verify→authorize→promote, при указанных предположениях об агенте, времени и доказательствах сохранности данных.

Это сильные стороны описанных путей, не рейтинг надёжности продуктов. [Перепроверка по проектам](architecture-recheck-matrix.ru.md) фиксирует оставшиеся ограничения.

## Существенные исправления

| Досье | Исправление | Почему это важно |
|---|---|---|
| [Masahiko pg_raft](masahiko-sawada-pg-raft/architecture-analysis.ru.md) | Маска замены двух колонок равна `{true,false}`: updater меняет current_term, но сохраняет прежний voted_for. Контракт native heap_modify_tuple независимо проверен. | Формулировка «term/vote устойчиво хранятся в PG-таблице» была слишком сильной. Таблица сохраняет именно те поля, которые реально заменены. Двойное голосование на запущенном PG не воспроизводилось. |
| [Neon](neon-safekeepers/architecture-analysis.ru.md) | Ограничение выдачи WAL на safekeeper не равно публикации pageserver. | Доказательство для одного компонента не устанавливает apply/read boundary другого. |
| [Geryon](geryon/architecture-analysis.ru.md) | JSON decode failure пропускает непосредственный Store cursor; FSM error логируется, после чего cursor движется. | Разные ветви ошибок нельзя описывать одинаковой семантикой progress. |
| [VALKV](valkv-pgcluster/architecture-analysis.ru.md) | Ошибка проверки состояния процесса преобразуется в false и пропускает stop/exit этой итерации watchdog. | Ошибка самого stop — не единственная ветвь отказа fencing. |
| [pgbattery](pgbattery/architecture-analysis.ru.md) | Backend eviction только предпринимается: ошибка termination логируется, а read-only closure может вернуть Fenced. | Результат fence не доказывает отзыв всех существующих сессий. |
| [Hyperion и fork](hyperiondb/architecture-analysis.ru.md) | Доступные rejoin/watchdog scripts теперь разобраны: ignored inplace stop, исчерпание poll и непроверенный final start. Выбор скрипта в deployment остаётся неизвестным. | «Внешний helper» не оправдывал отсутствие чтения доступного source. Marker/inplace ветви имеют разные outcomes. |
| [pg-agent](pg-agent-rs/architecture-analysis.ru.md) | Атомарный обычный apply не делает атомарной двухшаговую установку FSM/snapshot metadata. | Restart между этими записями требует отдельного reconciliation argument. |
| [ShardPG](shardpg/architecture-analysis.ru.md), [pgControlPlane](pg-control-plane/architecture-analysis.ru.md), [pg_leader](pg-leader/architecture-analysis.ru.md) и другие Q tables | Убраны устаревшие «baseline ещё не прослежен» и вымышленные control log/snapshot/index; уточнены term→timeline и term-map ответы. | Формально заполненная структура скрывала фактические ошибки шаблона. |

У [PySyncObj harness](patroni-raft/experiments/README.ru.md) обнаружена отдельная проблема переносимости: скопированный относительный путь мог подставить посторонний installed package. Теперь source root обязателен, package hashes проверяются; повтор на exact0.3.8 подтвердил результат, wrong-source negative control отвергнут. Прежний выполненный во внешнем cache результат остаётся действительным; это не process-kill/power-loss/Patroni-cluster test. Остальные прежние тесты в этом проходе проверялись по материалам, не запускались повторно.

## Что нужно для полного архитектурного досье

| Приоритет | Открытый разбор доступного кода | Отдельные исполняемые доказательства |
|---|---|---|
| Physical WAL systems | dirac buffer/checkpoint/prepared paths; ShardPG concurrent2PC и все transport/fork variants; Neon compute/pageserver, donor retention/membership; PolarDB special append/cache/learner paths | Rejected suffix после checkpoint, interrupted install, native promotion/publication и power-loss faults |
| HA/data quorum | Полная поддерживаемая topology/ACK-holder admission, смена sync set/member, реальные stop/eviction consumers и startup lease/role reconciliation | Paused host, direct old sessions, failed stop, недоступные freshest holders |
| Несколько хранилищ/FSM | Точный constructor/post-error recovery при FSM-new/progress-old или отставшей snapshot metadata, правила retention результатов и purge | Crash на каждой write/rename/COMMIT boundary, commit-unknown retry |
| Command/decision integration | ProtectDB log truncation/restart независимо от missing SQL ledger; Orochi prepared-outcome recovery; реальная конечная цель promotion и runtime wiring RAM | После появления связанного пути — SQL effect/progress и participant-restart faults |
| Клиенты и reads | Реальные proxy/driver consumers, cache expiry, snapshot/serving gates; topology/control reads отдельно от SQL | Lost reply, partial response, in-flight transaction и fresh-read/dependent-write tests |

Закрытый engine и неустановленная версия развёрнутой зависимости — разные ограничения. Публичный helper/library source не становится «недоступным» оттого, что его ещё не проследили. Реально отсутствующая реализация требует явной границы, а не TODO придумать функцию за автора.

## Ясность и ёмкость

Ценны конкретные цепочки проекта. Повторные общие PG-абзацы и механические Q1–Q20 увеличивают объём, иногда снижая точность. Явные противоречия исправлены; полный литературный rewrite не делался, чтобы сохранить технические доказательства. Следующая редактура должна ставить первыми объект/ACK/стык с PG/restart contract, использовать «неприменимо» для посторонних вопросов и оставлять подробности там, где они объясняют причинность и существенные ветви отказа. Содержательные RU/EN passages и исправления сопоставлены; это не полный литературный аудит перевода.

Читать вместе с [каталогом проблем интеграции](integration-problems.ru.md) и [охватом](deep-coverage.ru.md). Корпус уже поддерживает предметное сравнение и выбор экспериментов; безоговорочное утверждение о полном восстановлении всех критичных жизненных циклов пока не поддерживает.
