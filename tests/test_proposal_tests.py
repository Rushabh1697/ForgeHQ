import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from forgehq.api import create_app


class ProposalTestAPI(unittest.TestCase):
    def test_reruns_history_and_approval_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'app.py'
            source.write_text('original')
            app = create_app(root / 'api.sqlite3', 'x' * 32)
            with TestClient(app, base_url='http://127.0.0.1') as client:
                auth = {'Authorization': 'Bearer ' + 'x' * 32}
                with patch('forgehq.coding.OllamaAdapter.generate', return_value='proposed'):
                    proposal = client.post('/coding/proposals', headers=auth, json={'folder': folder, 'name': 'app.py', 'model': 'test', 'instruction': 'Edit'}).json()
                path = '/coding/proposals/' + proposal['id']
                self.assertEqual(client.post(path + '/tests', json={'command': ['python']}).status_code, 401)
                self.assertEqual(client.post(path + '/tests', headers=auth, json={'command': []}).status_code, 422)
                with patch('forgehq.project_tests.run_tests', side_effect=[{'status': 'failed', 'output': 'failure'}, {'status': 'passed', 'output': 'success'}]):
                    for status in ('failed', 'passed'):
                        response = client.post(path + '/tests', headers=auth, json={'command': ['python', '-m', 'unittest']})
                        self.assertEqual(response.status_code, 200, response.text)
                        self.assertEqual(response.json()['status'], status)
                history = client.get(path + '/tests', headers=auth).json()
                self.assertEqual([run['status'] for run in history], ['passed', 'failed'])
                self.assertEqual(source.read_text(), 'original')
                self.assertEqual(client.post(path, headers=auth, json={'approve': True}).status_code, 200)
                self.assertEqual(source.read_text(), 'proposed')
                self.assertEqual(client.post(path + '/tests', headers=auth, json={'command': ['python']}).status_code, 409)
