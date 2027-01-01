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

    def test_saved_proposals_reopen_after_restart_and_custom_image(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'app.py'
            source.write_text('original')
            db_path = root / 'api.sqlite3'
            auth = {'Authorization': 'Bearer ' + 'x' * 32}

            with TestClient(create_app(db_path, 'x' * 32), base_url='http://127.0.0.1') as client:
                with patch('forgehq.coding.OllamaAdapter.generate', return_value='first'):
                    p1 = client.post('/coding/proposals', headers=auth, json={'folder': folder, 'name': 'app.py', 'model': 'test', 'instruction': 'First'}).json()
                with patch('forgehq.coding.OllamaAdapter.generate', return_value='second'):
                    p2 = client.post('/coding/proposals', headers=auth, json={'folder': folder, 'name': 'app.py', 'model': 'test', 'instruction': 'Second'}).json()

                self.assertEqual(client.get('/coding/proposals').status_code, 401)
                self.assertEqual(client.get('/coding/test-images').status_code, 401)
                with patch('forgehq.project_tests.list_local_images', return_value={'available': True, 'default': 'python:3.12-slim', 'images': ['python:3.12-slim', 'deps:1']}):
                    images = client.get('/coding/test-images', headers=auth)
                self.assertEqual(images.status_code, 200)
                self.assertEqual(images.json()['images'], ['python:3.12-slim', 'deps:1'])

                bad_image = client.post('/coding/proposals/' + p2['id'] + '/tests', headers=auth, json={'command': ['python'], 'image': '--bad'})
                self.assertEqual(bad_image.status_code, 400)

                with patch('forgehq.project_tests.run_tests', return_value={'status': 'passed', 'image': 'deps:1', 'exit_code': 0, 'output': 'ok'}) as runner:
                    run = client.post('/coding/proposals/' + p2['id'] + '/tests', headers=auth, json={'command': ['python', '-m', 'unittest'], 'image': 'deps:1'})
                self.assertEqual(run.status_code, 200)
                self.assertEqual(runner.call_args.kwargs.get('image'), 'deps:1')

            # Reopen in a fresh app instance to confirm persistence across restart.
            with TestClient(create_app(db_path, 'x' * 32), base_url='http://127.0.0.1') as client:
                listed = client.get('/coding/proposals', headers=auth)
                self.assertEqual(listed.status_code, 200)
                items = listed.json()
                self.assertEqual([item['id'] for item in items], [p2['id'], p1['id']])
                self.assertEqual(items[0]['test_count'], 1)
                self.assertEqual(items[0]['last_test_status'], 'passed')
                self.assertEqual(items[0]['files'], [{'name': 'app.py', 'operation': 'edit'}])

                reopened = client.get('/coding/proposals/' + p2['id'], headers=auth)
                self.assertEqual(reopened.status_code, 200)
                body = reopened.json()
                self.assertEqual(body['status'], 'pending')
                self.assertIn('second', body['diff'])
                self.assertFalse(body['office_task'])
                self.assertEqual(body['tests'][0]['image'], 'deps:1')
                self.assertEqual(client.get('/coding/proposals/' + '0' * 32, headers=auth).status_code, 404)

                # Approve reopened proposal.
                self.assertEqual(client.post('/coding/proposals/' + p2['id'], headers=auth, json={'approve': True}).status_code, 200)
                self.assertEqual(source.read_text(), 'second')
