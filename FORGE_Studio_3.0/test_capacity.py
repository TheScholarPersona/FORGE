"""Real SQLite capacity, sync patch and snapshot recovery using disposable data.

No browser, encryption or device acceptance is implied by this test.
"""
import copy
import json
import pathlib
import sqlite3
import tempfile
import time
import sys
import FORGE_Server as core
import delta_sync
from platform_hardening import read_fast


def note(i, body=''):
    return dict(id='n'+str(i), title='Notiz '+str(i), body=body,
                createdAt='2026-11-29', updatedAt='2026-11-29')


def mind(notes):
    return dict(mind=dict(version=1, notes=notes, edges=[], vectors=[]))


def reject(state):
    try:
        core.validate_mind(state)
    except AssertionError:
        return
    raise AssertionError('Invalid capacity accepted')


core.validate_mind(mind([note(i) for i in range(1000)]))
reject(mind([note(i) for i in range(1001)]))
core.validate_mind(mind([note(0, 'a'*50000)]))
reject(mind([note(0, 'a'*50001)]))
core.validate_mind(mind([note(0, '😀'*25000)]))
reject(mind([note(0, '😀'*25001)]))
notes = [note(i, 'Ä'*4000) for i in range(1000)]
core.validate_mind(mind(notes))
reject(mind([dict(n, body=n['body']+'x') if i == 0 else n for i, n in enumerate(notes)]))
state = dict(format='forge-studio', version=1, revision=0, settings={'theme':'dark'},
             apps=[dict(id='a', name='Kapazität', tables=[dict(id='t', name='Test',
                 fields=[dict(id='f'+str(i), name='Feld '+str(i), type='text') for i in range(10)],
                 records=[dict(id='r'+str(i), values={'f'+str(j):'Wert '+str(i)+' '+str(j) for j in range(10)}) for i in range(25000)])])],
             **mind(notes))
core.validate(state)
with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    with sqlite3.connect(str(folder/'live.sqlite')) as db:
        # Same reader used by the recommended hardened launcher.
        core.read = read_fast
        started = time.perf_counter()
        core.write(db, state)
        initial_ms = (time.perf_counter()-started)*1000
        token = delta_sync.meta(db)
        before = copy.deepcopy(state)
        state['revision'] = 1
        state['apps'][0]['tables'][0]['records'][-1]['values']['f0'] = 'Geändert'
        state['mind']['notes'][-1]['body'] = 'Remote-Änderung'
        core.validate(state)
        started = time.perf_counter()
        core.write(db, state)
        update_ms = (time.perf_counter()-started)*1000
        pull = delta_sync.pull(db, read_fast(db), token['stream'], token['head'], 0)
        assert pull['kind'] == 'delta' and len(pull['changes']) == 1
        assert delta_sync.apply(before, pull['changes'][0]['patch']) == state
        started = time.perf_counter()
        with sqlite3.connect(str(folder/'snapshot.sqlite')) as snapshot:
            db.backup(snapshot)
        backup_ms = (time.perf_counter()-started)*1000
    # Reopen an independent snapshot; no access to the original connection.
    with sqlite3.connect(str(folder/'snapshot.sqlite')) as recovered:
        assert read_fast(recovered) == state
        assert recovered.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        assert recovered.execute('PRAGMA foreign_key_check').fetchall() == []
    print(json.dumps(dict(status='PASS', records=25000, notes=1000,
        initial_write_ms=round(initial_ms, 2), update_ms=round(update_ms, 2),
        sqlite_backup_ms=round(backup_ms, 2), database_mib=round((folder/'snapshot.sqlite').stat().st_size/1024/1024, 2))))
print('PASS server limits, emoji parity, 25k records/1k notes, delta reconstruction, independent SQLite snapshot recovery')

if '--http' in sys.argv:
    import base64
    import os
    import shutil
    import socket
    import subprocess
    import urllib.request
    import urllib.error
    import uuid
    with tempfile.TemporaryDirectory() as folder:
        folder = pathlib.Path(folder)
        root = pathlib.Path(__file__).parent
        for name in ('FORGE_Server.py', 'FORGE_Hardened.py', 'FORGE_NodeRED.py',
                     'platform_hardening.py', 'delta_sync.py', 'formula_validation.py',
                     'factory_validation.py', 'intelligence_gateway.py', 'agent_gateway.py',
                     'FORGE_Studio_1.0.html'):
            shutil.copy(root/name, folder/name)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith('FORGE_')}
        with (folder/'server.log').open('w') as log:
            proc = subprocess.Popen([sys.executable, str(folder/'FORGE_Hardened.py'),
                                     '--port', str(port), '--no-browser'], env=env,
                                    stdout=log, stderr=subprocess.STDOUT)
            try:
                for _ in range(100):
                    if (folder/'FORGE_Passwort.txt').exists():
                        break
                    if proc.poll() is not None:
                        raise AssertionError((folder/'server.log').read_text())
                    time.sleep(.05)
                password = (folder/'FORGE_Passwort.txt').read_text().strip()
                auth = 'Basic '+base64.b64encode(('forge:'+password).encode()).decode()
                def request(path, body=None, expected=200):
                    raw = None if body is None else json.dumps(body, ensure_ascii=False).encode()
                    req = urllib.request.Request('http://127.0.0.1:'+str(port)+path,
                        data=raw, headers={'Authorization':auth, 'Content-Type':'application/json', 'X-Forge-Write':'1'})
                    try:
                        with urllib.request.urlopen(req, timeout=60) as response:
                            code, data = response.status, response.read()
                    except urllib.error.HTTPError as exc:
                        code, data = exc.code, exc.read()
                    assert code == expected, (path, code, data[:200])
                    return json.loads(data) if data else None
                request('/api/workspace', {'workspace':before, 'baseRevision':None})
                client_a = request('/api/sync')
                client_b = copy.deepcopy(client_a)
                def batch(client, device, target):
                    return dict(device=device, name='Capacity test', changeId=str(uuid.uuid4()),
                        stream=client['stream'], token=client['token'],
                        baseRevision=client['revision'], patch=delta_sync.diff(client['workspace'], target))
                first = batch(client_a, str(uuid.uuid4()), state)
                receipt = request('/api/sync', first)
                assert receipt['revision'] == 1
                replay = request('/api/sync', first)
                assert replay['replayed'] and replay['token'] == receipt['token']
                remote = copy.deepcopy(before)
                remote['mind']['notes'][0]['title'] = 'Zweiter Client'
                second = batch(client_b, str(uuid.uuid4()), remote)
                request('/api/sync', second, 409)
                pull = request('/api/sync?stream='+client_b['stream']+'&token='+client_b['token']+'&revision=0')
                assert pull['kind'] == 'delta'
                synced = delta_sync.apply(client_b['workspace'], pull['changes'][0]['patch'])
                assert synced == state
                # Explicit rebase of this independent edit after the conflict.
                rebased = copy.deepcopy(synced)
                rebased['mind']['notes'][0]['title'] = 'Zweiter Client'
                client_b.update(workspace=synced, token=pull['token'], revision=pull['revision'])
                second = batch(client_b, second['device'], rebased)
                assert request('/api/sync', second)['revision'] == 2
                rebased['revision'] = 2
                assert request('/api/workspace') == rebased
                assert request('/api/hardening/health')['integrity'] == 'ok'
                # Exercise the targeted path at the last record in the large
                # workspace, including both timestamps and client revision.
                cursor = request('/api/sync')
                single = copy.deepcopy(rebased)
                single['revision'] = 3
                single['updatedAt'] = '2026-11-29T12:00:00Z'
                row = single['apps'][0]['tables'][0]['records'][-1]
                row['values']['f1'] = 'HTTP single-cell change'
                row['updatedAt'] = single['updatedAt']
                cell = batch(cursor, str(uuid.uuid4()), single)
                assert len(cell['patch']) == 4
                accepted = request('/api/sync', cell)
                assert accepted['revision'] == 3
                assert request('/api/sync', cell)['token'] == accepted['token']
                assert request('/api/workspace') == single
                pull = request('/api/sync?stream='+cursor['stream']+'&token='+cursor['token']+'&revision=2')
                assert delta_sync.apply(rebased, pull['changes'][0]['patch']) == single
                stale = dict(cell, changeId=str(uuid.uuid4()))
                request('/api/sync', stale, 409)
                failed = copy.deepcopy(single)
                failed['apps'][0]['tables'][0]['records'][-1]['values']['f1'] = 'Must roll back'
                next_cursor = dict(cursor, workspace=single, token=accepted['token'], revision=3)
                failure = batch(next_cursor, cell['device'], failed)
                with sqlite3.connect(str(folder/'FORGE.sqlite')) as db:
                    events_before = db.execute('SELECT COUNT(*) FROM forge_events').fetchone()[0]
                    db.execute("CREATE TRIGGER fail_cell_journal BEFORE INSERT ON forge_sync_journal BEGIN SELECT RAISE(ABORT,'test cell rollback'); END")
                request('/api/sync', failure, 400)
                assert request('/api/workspace') == single
                with sqlite3.connect(str(folder/'FORGE.sqlite')) as db:
                    assert db.execute('SELECT COUNT(*) FROM forge_events').fetchone()[0] == events_before
                    assert db.execute('SELECT COUNT(*) FROM forge_sync_journal').fetchone()[0] == 4
                    assert db.execute('SELECT revision FROM forge_sync_devices WHERE id=?', (cell['device'],)).fetchone()[0] == 3
                    db.execute('DROP TRIGGER fail_cell_journal')
                print('PASS large hardened HTTP/SQLite: two clients, stale revision rejected, delta pull, explicit rebase, idempotent retry, complete final state')
                print('PASS large single-cell HTTP/SQLite: last record + timestamps, exact delta reconstruction, replay, stale cursor, journal failure rollback and device revision')
            finally:
                proc.terminate()
                proc.wait(timeout=10)
