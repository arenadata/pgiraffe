# VALKV-LABS/pgcluster: глубокий архитектурный разбор

[English](architecture-analysis.md) | Русский

2026-12-18; pinned commit [`6941cb7045f6b723d7f8a2e9a4d80bb5df13c798`](https://github.com/VALKV-LABS/pgcluster/tree/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798). Разбор исходников и явно указанные проверки; границы выводов заданы ниже.

## Runtime, истории и состояние

Реальный runtime создаёт SledLogStorage и пустой TopologyStateMachine, соединяет через storage adaptor OpenRaft и передаёт `Raft::new`. Placeholder `raft/node.rs` не является выбранным executable path. Log содержит topology/mode/primary/backup commands, не SQL/WAL. Agents выполняют действия PG отдельно от controller FSM. [runtime construction](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/mod.rs#L100-L160)

```text
control commands -> OpenRaft + sled log/vote -> in-memory topology FSM/watch
live PG positions -> candidate -> agent pg_promote -> SetPrimary
SQL -> native PG WAL/streaming/SyncRep независимо
```

| Состояние | Устойчивая граница | Restart |
| --- | --- | --- |
| Vote/entries | sled insert/batch и tree.flush, errors возвращаются | Protocol state сохраняется при соблюдении полного storage contract. |
| Topology/membership/last applied | Process-local locks, memory apply/watch | Startup создаёт пустой FSM. |
| Built/installed snapshot | JSON bytes/metadata в памяти | Методы не записывают durable installed generation. |
| PGDATA/history | Native PG под agent | Metadata snapshot его не восстанавливает. |
| Contact/safe mode | Monotonic tracker agent | Начинает non-safe; потеря контакта позже меняет admission. |

[vote/log persistence](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/storage.rs#L157-L189); [apply/snapshot](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L104-L175); [install/current snapshot](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/state_machine.rs#L177-L223); [safe-mode timer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/heartbeat.rs#L20-L90). Volatile FSM допустим, только если trusted retained log или durable snapshot могут его восстановить. После log purge рассмотренные методы не дают устойчивого compacted image. Restart всех controllers требует недостающего здесь recovery evidence. Это source-derived schedule, не выполненная потеря кластера.

## Normal и partial-failure paths

Candidate selection заново опрашивает agents с timeouts. SyncStrict требует ответа всех configured nonexternal standby, затем ранжирует LSN/priority. Для описанного ANY1/two-standby случая это позволяет спросить возможного последнего ACK holder ценой availability. Это не Raft RequestVote по PG WAL; scalar positions требуют общей истории. [live data eligibility](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/candidate.rs#L13-L108)

`trigger_failover` вызывает Promote и проверяет выход из recovery **до** SetPrimary. Временная timeline hardcoded1. Ошибка SetPrimary логируется; event/repointing продолжаются. Реальная PG role и committed topology могут разойтись. Failed metadata publication не означает, что promotion не случился. Подтверждённого stop старого PG в этой функции нет; необходимы отдельные agent fencing, mode/data eligibility. [promote/publication](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/failover/mod.rs#L73-L141)

Seed/repoint/slots/native replication независимо наполняют PGDATA; это не control InstallSnapshot. Failed old primary не включается в немедленное repointing. PG membership и Raft voters различаются. Primary COMMIT/MVCC штатные, зависят от настроек и не привязаны к topology applied index.

## Полномочия и watchdog agent

Quorum lease проверяет connectivity текущих control voters, отсчитывает renewal от начала round. NodeMonitor отправляет heartbeats только при текущем лидерстве **и** действующем lease: это сильнее произвольной отправки heartbeat достижимым controller. Но connectivity не даёт exclusive vote/WAL certificate; отдельно существенна проверка Raft leader. [quorum lease](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/raft/lease.rs#L78-L121); [actual heartbeat producer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/pgcluster/src/node_monitor/mod.rs#L186-L209)

Heartbeat receiver просто обновляет tracker. Safe mode первоначально false; watchdog после timeout ставит safe mode и время входа. Promote отвергается в safe mode. Другая task после дополнительного fence timeout проверяет PG running, вызывает immediate stop и выходит; при stop error логирует и тоже выходит. Если is_running возвращает error, unwrap_or(false) пропускает stop/exit в этой итерации и task продолжает polling; ошибка observation поэтому может откладывать fencing. Defaults: 10s contact timeout плюс 30s fence delay. Detached agent пропускает этот путь; fence timeout0 отключает stop. Это timing/enforcement contract, не мгновенный отзыв remote authority. Зависший agent/host задерживает task. [heartbeat receiver](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/server.rs#L500-L511); [safe-mode timer](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/heartbeat.rs#L20-L90); [hard-fence task](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/main.rs#L100-L143); [promotion action](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/server.rs#L140-L166); [default timeouts](https://github.com/VALKV-LABS/pgcluster/blob/6941cb7045f6b723d7f8a2e9a4d80bb5df13c798/vk-agent/src/config.rs#L102-L117)

В показанной promote-before-publication sequence нет соответствующего expiry hold-down. Возможность безопасно открыть другой primary раньше зависит от полного mode/eligibility/access policy. SyncStrict, ожидающий всех standby, может заблокировать сценарий: нельзя объявлять split brain при любой конфигурации только из различия таймеров.

## Свойства и failure schedules

| Механизм | Основание/статус |
| --- | --- |
| Figure 2 stable vote/log | Реальный sled flush adapter; все core rules dependency заново не доказаны. |
| Matching/current-term commit | Принадлежат OpenRaft; native PG LSN используется для admission, не Raft log match. |
| Ordered control apply | Цикл entries/update last_log/watch; effects — topology, не завершённые действия PG. |
| §7 snapshot/restart | Memory install сам не восстанавливает purged topology после restart. |
| §6 membership | Library updates меняют memory membership; PG catch-up независим. Полный operator transition/crash campaign не выполнен. |
| §8 reads/clients | Control watch/routing не удостоверяет SQL snapshots и не дедуплицирует SQL retries. |

Различающие сценарии: purge/restart controllers; successful promote/failed SetPrimary; pause agent дольше fence deadlines; возврат detached/off-fence узла; ответ divergent-history узла с большим LSN. В каждом нужны конкретные modes/preconditions. Rust build, agents, VALKV PG cluster и fault tests не запускались: выводы основаны на связных source paths, не на отсутствии toolchain.

**Q4/Q9:** отдельный durable control log и неполное сохранение compacted FSM. **Q10:** control LogId не удостоверяет PG prefix. **Q11/Q13/Q15:** seed/repoint/rebuild — PG lifecycle. **Q16/Q17:** native MVCC/replay не изменены, SQL commit/read gate нет. **Q20:** promotion/metadata order требует reconciliation. Q1–Q3/Q5–Q8 про native-WAL encoding и Q18/Q19 про publication/locks этой системой не реализованы.


## Ответы на отдельные вопросы Q1–Q20

Таблица уточняет применимость к native-WAL проекту PGiraffe; доказательства и ограничения приведены выше.

| Вопрос | Механизм / граница |
| --- | --- |
| Q1 | Consensus не меняет native WAL headers; объект согласования — control metadata. |
| Q2 | Control log indexes отдельны от native record-end LSN; общего position mapping нет. |
| Q3 | Control terms не PostgreSQL timelines; единая branch identity из них не следует. |
| Q4 | Sled vote/log flush durable; topology FSM/applied/membership/snapshots in-memory. |
| Q5 | Entry соответствует control command, не одному native WAL record. |
| Q6 | Native term-start WAL record нет; control leader authority проверяется отдельно. |
| Q7 | RM_RAFT_ID/native consensus WAL resource manager в проверенном пути нет. |
| Q8 | Native term-to-WAL-position map и его rebuild procedure нет. |
| Q9 | После purge нет durable compacted FSM generation в build/install paths; native checkpoint certificate нет. |
| Q10 | Control entry identity не доказывает PG WAL prefix или timeline ancestry. |
| Q11 | Agent seed/repoint/rebuild отдельно; watchdog stop отложен/configurable, не confirmed remote fencing при promote. |
| Q12 | Измеренной границы native speculative WAL/pages/checkpoint divergence нет. |
| Q13 | Rewind-versus-rebuild crossover не измерен; physical repair отдельна от control recovery. |
| Q14 | Native PG может сохранять speculative changes; page-persistence exclusion не добавлен. |
| Q15 | Agent seed/streaming отдельно от control snapshot; learner/control recovery не устанавливает PGDATA. |
| Q16 | Native SyncRep/MVCC зависят от settings; SyncStrict опрашивает все nonexternal standbys для eligibility, не SQL apply. |
| Q17 | SQL ReadIndex-to-MVCC snapshot/replay barrier этот control path не реализует. |
| Q18 | SQL publication-gap/complete-prefix fresh-read mechanism не добавлен. |
| Q19 | Протокола SQL ReadIndex wait, заблокированного собственным standby lock, нет. |
| Q20 | Promote предшествует SetPrimary; failed proposal не отменяет PG promotion. Fresh LSN probes требуют common-history/sync assumptions. |
