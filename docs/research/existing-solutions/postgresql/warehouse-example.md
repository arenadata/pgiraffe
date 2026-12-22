# Warehouse example: reserve two units

English | [Русский](warehouse-example.ru.md) · [Question 7](analysis-questions.md) · [Adoption paths](README.md#application-adoption)

The example targets PostgreSQL 11 or later. Only the final section reports observed results on stock PostgreSQL 17.12. Check the dossier for each target's limits. Use a separate, empty test database for each CI job. Run one client at a time except in the concurrency test. Save the blocks under the file names shown. Run commands from that directory.

## A. New database

The administrator provides a writable database, `psql` with libpq, and a login with `CONNECT` and database `CREATE` privileges. For this isolated example, the same login owns the schema and runs the client. A separate application role needs `CONNECT`, schema `USAGE`, `SELECT` on both tables, `INSERT` on orders and `UPDATE` on stock. Use the actual writer address and authentication settings. The examples assume a configured login and accessible hosts.

### setup.sql

```sql
BEGIN;
CREATE SCHEMA warehouse;
CREATE TABLE warehouse.stock (
    sku integer PRIMARY KEY,
    available integer NOT NULL CHECK (available >= 0)
);
CREATE TABLE warehouse.orders (
    order_id bigint PRIMARY KEY,
    sku integer NOT NULL REFERENCES warehouse.stock (sku),
    qty integer NOT NULL CHECK (qty > 0)
);
INSERT INTO warehouse.stock VALUES (1, 10);
COMMIT;
```

Run setup once. Choose **one** client below for order 101.

```sh
export DSN='host=writer port=5432 dbname=warehouse_test user=warehouse_app'
psql -X -v ON_ERROR_STOP=1 "$DSN" -f setup.sql
```

### order.sql

```sql
BEGIN;
INSERT INTO warehouse.orders (order_id, sku, qty) VALUES (:'order_id', 1, 2);
UPDATE warehouse.stock SET available = available - 2 WHERE sku = 1;
COMMIT;
SELECT available FROM warehouse.stock WHERE sku = 1;
```

```sh
psql -X -v ON_ERROR_STOP=1 "$DSN" -v order_id=101 -f order.sql
```

### order.py

For the Python alternative, use Python 3.11 in a virtual environment with a compatible Psycopg 3 binary package. The SQL client does not need Python.

```sh
python -m pip install 'psycopg[binary]>=3,<4'
```

```python
import os
import sys

import psycopg

order_id = int(sys.argv[1])
with psycopg.connect(os.environ["DSN"], autocommit=True) as db:
    with db.transaction():
        db.execute(
            "INSERT INTO warehouse.orders (order_id, sku, qty) VALUES (%s, 1, 2)",
            (order_id,),
        )
        db.execute("UPDATE warehouse.stock SET available = available - 2 WHERE sku = 1")
    print(db.execute("SELECT available FROM warehouse.stock WHERE sku = 1").fetchone()[0])
```

```sh
python order.py 101
```

Both clients expect `8`. The foreign key requires SKU 1. The primary key rejects duplicate orders. The stock check rejects a negative balance. Each error aborts the transaction, including any insert. The update subtracts from the stored value. The separate read uses the writer after commit. Concurrent orders can change that value before the read.

## B. Existing database

For a migration rehearsal, prepare the example on stock PostgreSQL **before** migration. Start with an empty test database and run setup once. For an existing fixture, check its state instead. Never rerun setup on populated data.

**Before:** use the original server and the code above. Run 101 only if the initial balance is 10 and no orders exist.

```sh
export DSN='host=standalone port=5432 dbname=warehouse_test user=warehouse_app'
python order.py 101
```

Follow the dossier's backup, migration, writer isolation and cutover steps. Confirm order 101 and balance 8 on the target before new writes. Stop if the target cannot preserve ordinary tables or transaction semantics.

**After:** for a compatible target, change the address if necessary. Keep `order.py` unchanged. Use a fresh ID. Expect `6`.

```sh
export DSN='host=writer port=5432 dbname=warehouse_test user=warehouse_app'
python order.py 102
```

For `psql`, substitute the same `order.sql` command in both cases. Change `-v order_id=101` to `-v order_id=102` after migration. Neither client needs a consensus library for this interface. Check driver, pool and routing support separately. After target writes, reconcile those writes before switching back.

## Checks and failure limits

Run these checks on the writer. Repeat them on an identified replica after replay or on an independently recovered database. Check the node identity and recovery position as the dossier specifies.

```sql
SELECT order_id, sku, qty FROM warehouse.orders ORDER BY order_id;
SELECT sku, available FROM warehouse.stock ORDER BY sku;
```

Expect `(101, 1, 2)` and stock `(1, 8)`. After 102, expect both orders with quantity 2 and stock `(1, 6)`. A writer read proves neither replication nor survival after failover. Stock PostgreSQL tests the application only. Test quorum loss, reconnection, replay and promotion on the actual cluster. A second connection to the writer is a negative control for replica identification.

For each error test, use a separate fresh fixture. Repeat a confirmed 101, or set `available = 1` for SKU 1 before the first order, or delete SKU 1 before the first order. Expect an error and no change from the state immediately before the failed request. Check both tables.

`ON_ERROR_STOP` stops the script. Psycopg reports database errors as `psycopg.Error` subclasses. Neither client retries. A lost `COMMIT` reply leaves the outcome unknown. A failed read can follow a successful commit. Reconnect to the confirmed writer after recovery. Check the original ID, SKU, quantity and stock against the request history. An absent row on a lagging replica proves nothing. A unique ID does not provide automatic request deduplication. Never retry blindly or assign a new ID to an unresolved request.

## Test results on stock PostgreSQL

**20 of 20 passed:** two editions, two clients, five cases each. The test used Ubuntu arm64, PostgreSQL and `psql` 17.12 (libpq 19.0 for `psql`), Python 3.12.3 and Psycopg 3.3.10 (libpq 18.7).

Use one server with `listen_addresses=''` and a private Unix socket. Create `warehouse_app` with `LOGIN`. For each case, create a fresh database owned by that role. Set `DSN` to `host=<socket-directory> port=56373 dbname=<case> user=warehouse_app`. Run `setup.sql` once and use one client type per case. Check both tables through a new connection after each case.

1. **Success:** 101 returned 8, then 102 returned 6. Both orders persisted with quantity 2.
2. **Duplicate:** a second 101 failed on `orders_pkey`. One order remained. Stock stayed at 8.
3. **Missing SKU:** after `DELETE FROM warehouse.stock WHERE sku=1`, 101 failed on `orders_sku_fkey`. Both tables stayed empty.
4. **Insufficient stock:** after `UPDATE warehouse.stock SET available=1 WHERE sku=1`, 101 failed on `stock_available_check`. No order persisted. Stock stayed at 1.
5. **Concurrency:** in another session, run `BEGIN; SELECT * FROM warehouse.stock FOR NO KEY UPDATE;`. Start six clients with IDs 101–106. Wait until `pg_stat_activity` shows all six updates waiting on locks. Run `COMMIT` in the locking session. Five orders persisted. One failed on `stock_available_check`. Stock reached 0. The rejected ID varied.

For expected errors, `psql` exited with status 3 and Python with status 1. This test covered one writer only. It did not test Python 3.11, other server versions, migration, replication or failover.
