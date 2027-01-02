import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from forgehq.api import create_app


class WorkspaceTests(unittest.TestCase):
    def test_saved_presets_persist_and_require_session(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / 'api.sqlite3'
            auth = {'Authorization': 'Bearer ' + 'x' * 32}
            with TestClient(create_app(db, 'x' * 32), base_url='http://127.0.0.1') as client:
                self.assertEqual(client.get('/coding/workspaces').status_code, 401)
                data = {'name': 'My app', 'folder': folder, 'adapter': 'codex'}
                self.assertEqual(client.post('/coding/workspaces', headers=auth, json=data).status_code, 200)
                data['name'] = 'Renamed app'
                self.assertEqual(client.post('/coding/workspaces', headers=auth, json=data).status_code, 200)
                data['folder'] = str(Path(folder) / 'missing')
                self.assertEqual(client.post('/coding/workspaces', headers=auth, json=data).status_code, 400)
            with TestClient(create_app(db, 'x' * 32), base_url='http://127.0.0.1') as client:
                items = client.get('/coding/workspaces', headers=auth).json()
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]['name'], 'Renamed app')
                self.assertEqual(items[0]['adapter'], 'codex')
