# Single PostgreSQL: user-experience baseline

[Русский](baseline.ru.md) · [Registry](README.md)

**Baseline is not an ideal failure-free server.** It uses PG 18.7/libpq 18.7: one endpoint, native backend per client session, local synchronous_commit=on, no standby/DCS/pooler. The application calls PQreset/new connect and handles SQLSTATE/transport errors; session state/open Tx do not migrate after loss. Backup/PITR and external machine replacement are not counted as built-in baseline failover.

[PG-CONNECT](sources.md#pg-connect) [PG-RESET](sources.md#pg-reset) [PG-COMMIT](sources.md#pg-commit) [PG-RESULT](sources.md#pg-result)

| ID | Status | Single-PG behavior |
| --- | --- | --- |
| [U01](scenario-catalog.md#u01) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U02](scenario-catalog.md#u02) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U03](scenario-catalog.md#u03) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [U04](scenario-catalog.md#u04) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U05](scenario-catalog.md#u05) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U06](scenario-catalog.md#u06) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U07](scenario-catalog.md#u07) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U08](scenario-catalog.md#u08) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U09](scenario-catalog.md#u09) | K/A | Native PG execution on one pinned backend without intermediaries: results/actions follow the catalogue. Errors, Tx boundaries, cancellation and timeouts still exist. |
| [U10](scenario-catalog.md#u10) | K/A | State belongs to a persistent PG session. It lasts until its own/session lifetime ends and does not migrate after reconnect. Native PG restrictions remain. |
| [U11](scenario-catalog.md#u11) | K/A | State belongs to a persistent PG session. It lasts until its own/session lifetime ends and does not migrate after reconnect. Native PG restrictions remain. |
| [U12](scenario-catalog.md#u12) | K/A | State belongs to a persistent PG session. It lasts until its own/session lifetime ends and does not migrate after reconnect. Native PG restrictions remain. |
| [U13](scenario-catalog.md#u13) | K/A | State belongs to a persistent PG session. It lasts until its own/session lifetime ends and does not migrate after reconnect. Native PG restrictions remain. |
| [U14](scenario-catalog.md#u14) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F01](scenario-catalog.md#f01) | A | The server is unavailable until recovery/replacement; no promotion copy exists. Sessions are lost; local recovery restores durable WAL history; sent-COMMIT outcome is checked separately. |
| [F02](scenario-catalog.md#f02) | A | Baseline has maintenance/restart, not primary switching. PG stop closes sessions; a new connect creates new ones, without backend-state preservation. |
| [F03](scenario-catalog.md#f03) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F04](scenario-catalog.md#f04) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F05](scenario-catalog.md#f05) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F06](scenario-catalog.md#f06) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F07](scenario-catalog.md#f07) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F08](scenario-catalog.md#f08) | K/A | A lost COMMIT response can leave the outcome unknown. PQreset creates a new session, does not replay the business operation or restore all old resources. |
| [F09](scenario-catalog.md#f09) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F10](scenario-catalog.md#f10) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F11](scenario-catalog.md#f11) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F12](scenario-catalog.md#f12) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [F13](scenario-catalog.md#f13) | A | Single-server DNS can become stale; there is no primary/standby selection or proxy-backend cache. Existing sockets do not follow DNS changes. |
| [F14](scenario-catalog.md#f14) | A | Local restart/recovery continues PG durable history; there is no other primary or divergent-former-primary rejoin procedure. |
| [F15](scenario-catalog.md#f15) | A | PG directly bounds backends, memory and locks. No external 20-connection queue exists; max_connections can cause 53300. |
| [C01](scenario-catalog.md#c01) | K/A | A lost COMMIT response can leave the outcome unknown. PQreset creates a new session, does not replay the business operation or restore all old resources. |
| [C02](scenario-catalog.md#c02) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [C03](scenario-catalog.md#c03) | K/A | A lost COMMIT response can leave the outcome unknown. PQreset creates a new session, does not replay the business operation or restore all old resources. |
| [C04](scenario-catalog.md#c04) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [C05](scenario-catalog.md#c05) | K/A | A lost COMMIT response can leave the outcome unknown. PQreset creates a new session, does not replay the business operation or restore all old resources. |
| [X01](scenario-catalog.md#x01) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |
| [X02](scenario-catalog.md#x02) | N | The corresponding pool/replica/controller/DCS/sync-ACK layer is absent. PG limits, network loss and local commit are not excluded. |

**Application action after failure:** identify cause/availability, create a new session, restore required parameters/resources and resolve uncertain write outcomes before retry. Normal PG SQL-ERROR semantics differ from lost-response uncertainty. This contract anchors every comparison; clustering adds another available copy but can add routing/session/consistency obligations.

[Session features and pooling modes](session-compatibility.md) · [Errors and COMMIT windows](settings.md)
