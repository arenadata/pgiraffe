"""Point checks through Dirac's real epoll proxy; reuses the saved lifecycle fixture.

Run only with the documented isolated fixture and a new empty --work-dir.
It uses fixture ports 27430..27432, 27440..27442, 27450..27453, 27460,
and local sender ports 47430..47432. No application PostgreSQL is used.
"""
import argparse
import ctypes as C
import getpass
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time


def main():
    ap = argparse.ArgumentParser()
    for arg in ['probe', 'pg-install', 'install-layout', 'work-dir']:
        ap.add_argument('--' + arg, required=True)
    a = ap.parse_args()
    work = Path(a.work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    assert not any(work.iterdir()), 'Use a new empty directory'
    for port in [*range(27430, 27433), *range(27440, 27443), *range(27450, 27454), 27460]:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('127.0.0.1', port))
            sock.listen(1)
    for port in range(47430, 47433):
        assert not Path(f'/tmp/.s.PGSQL.{port}').exists(), port

    pq = C.CDLL(str(Path(a.pg_install) / 'lib/libpq.so.5'))
    signatures = [
        ('PQconnectdb', C.c_void_p, [C.c_char_p]),
        ('PQstatus', C.c_int, [C.c_void_p]),
        ('PQexec', C.c_void_p, [C.c_void_p, C.c_char_p]),
        ('PQexecParams', C.c_void_p, [C.c_void_p, C.c_char_p, C.c_int, C.c_void_p, C.POINTER(C.c_char_p), C.c_void_p, C.c_void_p, C.c_int]),
        ('PQprepare', C.c_void_p, [C.c_void_p, C.c_char_p, C.c_char_p, C.c_int, C.c_void_p]),
        ('PQexecPrepared', C.c_void_p, [C.c_void_p, C.c_char_p, C.c_int, C.POINTER(C.c_char_p), C.c_void_p, C.c_void_p, C.c_int]),
        ('PQresultStatus', C.c_int, [C.c_void_p]),
        ('PQntuples', C.c_int, [C.c_void_p]),
        ('PQnfields', C.c_int, [C.c_void_p]),
        ('PQgetisnull', C.c_int, [C.c_void_p, C.c_int, C.c_int]),
        ('PQgetvalue', C.c_char_p, [C.c_void_p, C.c_int, C.c_int]),
        ('PQerrorMessage', C.c_char_p, [C.c_void_p]),
        ('PQresultErrorField', C.c_char_p, [C.c_void_p, C.c_int]),
        ('PQclear', None, [C.c_void_p]),
        ('PQfinish', None, [C.c_void_p]),
        ('PQsslInUse', C.c_int, [C.c_void_p]),
        ('PQconnectionUsedPassword', C.c_int, [C.c_void_p]),
        ('PQlibVersion', C.c_int, []),
        ('PQputCopyData', C.c_int, [C.c_void_p, C.c_char_p, C.c_int]),
        ('PQputCopyEnd', C.c_int, [C.c_void_p, C.c_char_p]),
        ('PQgetCopyData', C.c_int, [C.c_void_p, C.POINTER(C.c_void_p), C.c_int]),
        ('PQgetResult', C.c_void_p, [C.c_void_p]),
        ('PQfreemem', None, [C.c_void_p]),
        ('PQconsumeInput', C.c_int, [C.c_void_p]),
        ('PQnotifies', C.c_void_p, [C.c_void_p]),
        ('PQgetCancel', C.c_void_p, [C.c_void_p]),
        ('PQcancel', C.c_int, [C.c_void_p, C.c_char_p, C.c_int]),
        ('PQfreeCancel', None, [C.c_void_p]),
    ]
    for name, result_type, args in signatures:
        fn = getattr(pq, name)
        fn.restype = result_type
        fn.argtypes = args

    class Notify(C.Structure):
        _fields_ = [('channel', C.c_char_p), ('pid', C.c_int), ('payload', C.c_char_p)]

    conns = []
    result = {'source_revision': 'c7e4fd01ad32cf56181e77d43352d74adfb33aef',
              'scope': 'Real three-node PG18.7/libpq18.7, hook/fsync, both ledger sync flags true, epoll proxy; controlled stepdown. Not network partition, lost COMMIT reply or power loss.',
              'checks': {}}

    def connect(port=27450, extra='', user=None, expect=True):
        cs = f'host=127.0.0.1 port={port} dbname=postgres user={user or getpass.getuser()} connect_timeout=3 sslmode=disable {extra}'
        conn = pq.PQconnectdb(cs.encode())
        assert conn
        conns.append(conn)
        if expect:
            assert pq.PQstatus(conn) == 0, pq.PQerrorMessage(conn).decode()
        return conn

    def read_result(conn, r, ok=True):
        status = pq.PQresultStatus(r) if r else None
        state = pq.PQresultErrorField(r, ord('C')) if r else None
        data = {'status': status, 'sqlstate': state.decode() if state else None,
                'connection_status': pq.PQstatus(conn), 'rows': []}
        if status == 2:
            data['rows'] = [[None if pq.PQgetisnull(r, i, j) else pq.PQgetvalue(r, i, j).decode()
                             for j in range(pq.PQnfields(r))] for i in range(pq.PQntuples(r))]
        if status not in [1, 2, 3, 4]:
            data['error'] = pq.PQerrorMessage(conn).decode()
        if r:
            pq.PQclear(r)
        if ok:
            assert status in [1, 2, 3, 4], data
        return data

    def query(conn, sql, ok=True):
        return read_result(conn, pq.PQexec(conn, sql.encode()), ok)

    def wait(pred, timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = pred()
            if value:
                return value
            time.sleep(.1)
        raise TimeoutError('condition')

    def wait_file(name, timeout=140):
        def check():
            if (work / 'error.json').exists():
                raise RuntimeError((work / 'error.json').read_text())
            if (work / name).exists():
                return json.loads((work / name).read_text())
            assert proc.poll() is None, proc.returncode
        return wait(check, timeout)

    def notification(conn):
        assert pq.PQconsumeInput(conn) == 1
        ptr = pq.PQnotifies(conn)
        if not ptr:
            return None
        try:
            n = C.cast(ptr, C.POINTER(Notify)).contents
            return {'channel': n.channel.decode(), 'payload': n.payload.decode()}
        finally:
            pq.PQfreemem(ptr)

    started = time.monotonic()
    with (work / 'cluster.log').open('w') as log:
        proc = subprocess.Popen([a.probe, str(work), a.install_layout], stdout=log, stderr=subprocess.STDOUT)
        threads = []
        try:
            result['configuration'] = wait_file('ready.json')
            main_conn, peer, idle = connect(), connect(), connect()
            result['versions'] = {'libpq': pq.PQlibVersion(), 'server': query(main_conn, 'SHOW server_version')['rows'][0][0]}
            assert result['versions'] == {'libpq': 180007, 'server': '18.7'}, result['versions']
            query(main_conn, 'CREATE TABLE ux_rows(id integer PRIMARY KEY, note text)')
            query(main_conn, "INSERT INTO ux_rows VALUES (1,'committed')")
            query(main_conn, "BEGIN; INSERT INTO ux_rows VALUES (99,'rollback'); ROLLBACK")
            assert query(main_conn, 'SELECT count(*) FROM ux_rows')['rows'] == [['1']]
            result['checks']['simple_sql_transaction'] = {'passed': True}

            params = (C.c_char_p * 1)(b'41')
            ext = read_result(main_conn, pq.PQexecParams(main_conn, b'SELECT $1::integer+1', 1, None, params, None, None, 0))
            assert ext['rows'] == [['42']]
            read_result(main_conn, pq.PQprepare(main_conn, b'ux_extended', b'SELECT $1::integer+1', 1, None))
            prepared = read_result(main_conn, pq.PQexecPrepared(main_conn, b'ux_extended', 1, params, None, None, 0))
            assert prepared['rows'] == [['42']]
            result['checks']['extended_query'] = {'passed': True, 'exec_params': ext['rows'], 'prepared': prepared['rows']}

            assert query(main_conn, 'COPY ux_rows FROM STDIN')['status'] == 4
            payload = b'2\tcopy two\n3\tcopy three\n'
            assert pq.PQputCopyData(main_conn, payload, len(payload)) == 1
            assert pq.PQputCopyEnd(main_conn, None) == 1
            while True:
                r = pq.PQgetResult(main_conn)
                if not r:
                    break
                assert read_result(main_conn, r)['status'] == 1
            assert query(main_conn, 'COPY (SELECT * FROM ux_rows ORDER BY id) TO STDOUT')['status'] == 3
            output = bytearray()
            while True:
                p = C.c_void_p()
                n = pq.PQgetCopyData(main_conn, C.byref(p), 0)
                if n == -1:
                    break
                assert n > 0, n
                output.extend(C.string_at(p, n)); pq.PQfreemem(p)
            while True:
                r = pq.PQgetResult(main_conn)
                if not r:
                    break
                assert read_result(main_conn, r)['status'] == 1
            assert output == b'1\tcommitted\n2\tcopy two\n3\tcopy three\n', output
            result['checks']['copy_in_out'] = {'passed': True, 'rows': 3}
            assert query(peer, 'SELECT count(*) FROM ux_rows')['rows'] == [['3']]
            expected_rows = [['1', 'committed'], ['2', 'copy two'], ['3', 'copy three']]
            before_rows = query(peer, 'SELECT id,note FROM ux_rows ORDER BY id')['rows']
            assert before_rows == expected_rows, before_rows
            result['checks']['committed_rows_before'] = before_rows

            query(main_conn, "SET ux.token='before'; CREATE TEMP TABLE ux_temp(n int); PREPARE ux_sql AS SELECT 1")
            query(main_conn, 'BEGIN; DECLARE ux_cursor CURSOR WITH HOLD FOR SELECT generate_series(1,2); FETCH 1 FROM ux_cursor; COMMIT')
            assert query(main_conn, 'FETCH 1 FROM ux_cursor')['rows'] == [['2']]
            query(main_conn, 'SELECT pg_advisory_lock(63110099)')
            assert query(peer, 'SELECT pg_try_advisory_lock(63110099)')['rows'] == [['f']]
            query(main_conn, 'LISTEN ux_channel')
            query(peer, "NOTIFY ux_channel, 'before'")
            result['checks']['notify_before'] = wait(lambda: notification(main_conn))
            assert result['checks']['notify_before']['payload'] == 'before'
            assert query(main_conn, "SELECT current_setting('ux.token'),to_regclass('pg_temp.ux_temp') IS NOT NULL,(SELECT count(*) FROM pg_prepared_statements WHERE name IN ('ux_sql','ux_extended'))")['rows'] == [['before','t','2']]
            result['checks']['session_before'] = {'passed': True, 'held_cursor': True, 'advisory_lock': True, 'sql_and_protocol_prepared': True}

            cancel_conn = connect()
            cancel = pq.PQgetCancel(cancel_conn); assert cancel
            cancel_pid = query(cancel_conn, 'SELECT pg_backend_pid()')['rows'][0][0]
            canceled = {}
            t = threading.Thread(target=lambda: canceled.update(query(cancel_conn, 'SELECT pg_sleep(30)', False)))
            threads.append(t); t.start()
            wait(lambda: query(peer, f"SELECT state='active' AND wait_event='PgSleep' FROM pg_stat_activity WHERE pid={cancel_pid}")['rows'] == [['t']])
            err = C.create_string_buffer(256)
            assert pq.PQcancel(cancel, err, len(err)) == 1, err.value
            pq.PQfreeCancel(cancel)
            t.join(10); assert not t.is_alive()
            assert canceled['sqlstate'] == '57014' and canceled['connection_status'] == 0, canceled
            assert query(cancel_conn, 'SELECT 1')['rows'] == [['1']]
            result['checks']['cancel_query'] = canceled

            fixed_node = (result['configuration']['primary'] + 1) % 3
            standby = connect(port=27451 + fixed_node)
            observed = query(standby, 'SELECT pg_is_in_recovery(),current_setting(\'transaction_read_only\')')['rows']
            assert observed == [['t','on']], observed
            schema_present = query(standby, "SELECT to_regclass('ux_rows') IS NOT NULL")['rows']
            wait(lambda: query(standby, "SELECT to_regclass('ux_rows') IS NOT NULL")['rows'] == [['t']])
            wait(lambda: query(standby, 'SELECT count(*) FROM ux_rows')['rows'] == [['3']])
            standby_rows = query(standby, 'SELECT id,note FROM ux_rows ORDER BY id')['rows']
            assert standby_rows == expected_rows, standby_rows
            rejected = query(standby, "INSERT INTO ux_rows VALUES(77,'standby')", False)
            assert rejected['sqlstate'] == '25006', rejected
            result['checks']['fixed_standby_port'] = {'node': fixed_node, 'recovery_and_readonly': observed, 'initial_schema_present': schema_present, 'write_rejected': rejected, 'eventual_rows': 3, 'row_contents': standby_rows}

            query(main_conn, "CREATE ROLE ux_probe_user LOGIN PASSWORD 'probe-only-ephemeral-password'")
            assert query(main_conn, "SELECT rolpassword LIKE 'SCRAM-SHA-256$%' FROM pg_authid WHERE rolname='ux_probe_user'")['rows'] == [['t']]
            cert, key = work / 'server.crt', work / 'server.key'
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1', '-keyout', str(key), '-out', str(cert)], check=True, stdout=log, stderr=log)
            key.chmod(0o600)
            for i in range(3):
                data = work / 'w' / f'node{i}' / 'data'
                hba = data / 'pg_hba.conf'
                hba.write_text('host all ux_probe_user 127.0.0.1/32 scram-sha-256\n' + hba.read_text())
                with (data / 'postgresql.conf').open('a') as f:
                    f.write(f"\nssl=on\nssl_cert_file='{cert}'\nssl_key_file='{key}'\n")
                direct = connect(port=27430 + i)
                query(direct, 'SELECT pg_reload_conf()')
            time.sleep(.5)
            auth_opts = f'password=probe-only-ephemeral-password sslmode=verify-full sslrootcert={cert}'
            tls = connect(extra=auth_opts, user='ux_probe_user')
            assert pq.PQsslInUse(tls) == 1
            assert pq.PQconnectionUsedPassword(tls) == 1
            assert query(tls, 'SELECT current_user')['rows'] == [['ux_probe_user']]
            bad_auth = connect(extra='password=wrong-probe-password', user='ux_probe_user', expect=False)
            assert pq.PQstatus(bad_auth) == 1
            password_error = pq.PQerrorMessage(bad_auth).decode()
            assert 'password authentication failed' in password_error, password_error
            bad_name = connect(extra=f'host=wrong.invalid hostaddr=127.0.0.1 {auth_opts}', user='ux_probe_user', expect=False)
            assert pq.PQstatus(bad_name) == 1
            hostname_error = pq.PQerrorMessage(bad_name).decode()
            assert 'does not match host name' in hostname_error, hostname_error
            result['checks']['scram_tls'] = {'passed': True, 'ssl_in_use': True, 'password_used': True, 'scram_verifier': True, 'mode': 'verify-full', 'wrong_password_rejected': True, 'password_error': password_error, 'wrong_hostname_rejected': True, 'hostname_error': hostname_error, 'certificate': 'ephemeral self-signed test certificate shared by fixture nodes'}

            running = connect()
            running_pid = query(running, 'SELECT pg_backend_pid()')['rows'][0][0]
            interrupted = {}
            t2 = threading.Thread(target=lambda: interrupted.update(query(running, 'SELECT pg_sleep(60)', False)))
            threads.append(t2); t2.start()
            wait(lambda: query(peer, f"SELECT state='active' AND wait_event='PgSleep' FROM pg_stat_activity WHERE pid={running_pid}")['rows'] == [['t']])
            query(main_conn, "BEGIN; INSERT INTO ux_rows VALUES (999,'not committed')")
            (work / 'stepdown').touch()
            result['handover'] = wait_file('changed.json')
            t2.join(15); assert not t2.is_alive()
            assert interrupted['status'] == 7 and interrupted['connection_status'] == 1, interrupted
            result['checks']['running_query_after_handover'] = interrupted
            for name, conn in [('idle', idle), ('open_transaction', main_conn)]:
                got = query(conn, 'SELECT 1', False)
                assert got['status'] == 7 and got['connection_status'] == 1, got
                result['checks'][name + '_after_handover'] = got
            new = connect()
            after = query(new, "SELECT (SELECT count(*) FROM ux_rows),(SELECT count(*) FROM ux_rows WHERE id=999),current_setting('ux.token',true),to_regclass('pg_temp.ux_temp') IS NOT NULL,(SELECT count(*) FROM pg_prepared_statements),(SELECT count(*) FROM pg_cursors),(SELECT count(*) FROM pg_listening_channels()),pg_is_in_recovery()")['rows']
            assert after == [['3','0',None,'f','0','0','0','f']], after
            after_rows = query(new, 'SELECT id,note FROM ux_rows ORDER BY id')['rows']
            assert after_rows == expected_rows, after_rows
            missing = read_result(new, pq.PQexecPrepared(new, b'ux_extended', 1, params, None, None, 0), False)
            assert missing['sqlstate'] == '26000', missing
            cursor_missing = query(new, 'FETCH 1 FROM ux_cursor', False)
            assert cursor_missing['sqlstate'] == '34000', cursor_missing
            assert query(new, 'SELECT pg_try_advisory_lock(63110099)')['rows'] == [['t']]
            query(new, 'SELECT pg_advisory_unlock(63110099)')
            query(new, 'LISTEN ux_channel')
            notifier = connect(); query(notifier, "NOTIFY ux_channel, 'after'")
            assert wait(lambda: notification(new))['payload'] == 'after'
            tls_new = connect(extra=auth_opts, user='ux_probe_user')
            assert pq.PQsslInUse(tls_new) == 1
            assert pq.PQconnectionUsedPassword(tls_new) == 1
            assert query(tls_new, 'SELECT current_user')['rows'] == [['ux_probe_user']]
            result['checks']['new_session_after_handover'] = {'rows': after, 'row_contents': after_rows, 'missing_protocol_statement': missing['sqlstate'], 'missing_cursor': cursor_missing['sqlstate'], 'advisory_lock_available': True, 'listen_requires_registration': True, 'scram_tls_reconnect': True}
            result['passed'] = True
        except BaseException as e:
            result['failure'] = repr(e)
            raise
        finally:
            (work / 'stepdown').touch(); (work / 'stop').touch()
            try:
                result['cluster_exit'] = proc.wait(timeout=45)
            except subprocess.TimeoutExpired:
                proc.terminate(); result['cluster_exit'] = proc.wait(timeout=15)
            for t in threads:
                t.join(5)
            for conn in conns:
                pq.PQfinish(conn)
            result['seconds'] = round(time.monotonic() - started, 2)
            result['controller_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            (work / 'results.json').write_text(json.dumps(result, indent=2) + '\n')
    assert result.get('passed') and result['cluster_exit'] == 0, result
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
