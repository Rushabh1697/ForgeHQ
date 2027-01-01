import test_api
from unittest.mock import patch
import time


class OfficeCodingTest(test_api.ApiTest):
    def test_cancel_during_generation_prevents_review(self):
        import threading
        source = self.database.parent / 'cancel.py'
        source.write_text('original')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 2})
        task = self.change('POST', path + '/tasks', quota, {
            'title': 'Edit', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
        })
        entered, release = threading.Event(), threading.Event()
        def generate(*args):
            entered.set()
            release.wait(5)
            return 'unapproved'
        with patch('forgehq.coding.OllamaAdapter.generate', side_effect=generate):
            started = self.change('POST', path + '/start', task)
            self.assertTrue(entered.wait(2))
            cancelled = self.change('POST', path + '/tasks/' + task.json()['task_id'] + '/cancel', started)
            self.assertEqual(cancelled.status_code, 200)
            release.set()
            # Let the worker discard the stale attempt before closing the database.
            time.sleep(0.2)
        state = self.client.get(path + '/state', headers=self.auth).json()
        self.assertEqual(state['tasks'][0]['state'], 'cancelled')
        self.assertIsNone(state['tasks'][0]['coding']['review'])
        self.assertEqual(source.read_text(), 'original')

    def test_dispatch_review_approval(self):
        source = self.database.parent / 'source.py'
        source.write_text('before')
        other = self.database.parent / 'other.py'
        other.write_text('second')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 3})
        task = self.change('POST', path + '/tasks', quota, {
            'title': 'Edit source', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name + '\n- ' + other.name + '\n+ new.py', 'model': 'test-local',
        })
        self.assertEqual(task.status_code, 201, task.text)
        task_path = path + '/tasks/' + task.json()['task_id']
        with patch('forgehq.coding.OllamaAdapter.generate', return_value={'source.py': 'after', 'other.py': None, 'new.py': 'new module'}) as model:
            started = self.change('POST', path + '/start', task)
            self.assertEqual(started.status_code, 200)
            for _ in range(100):
                state = self.client.get(path + '/state', headers=self.auth)
                if state.json()['tasks'][0]['state'] == 'reviewing':
                    break
                time.sleep(0.01)
            self.assertEqual(state.json()['tasks'][0]['state'], 'reviewing')
            self.assertEqual(model.call_count, 1)
        self.assertEqual(source.read_text(), 'before')
        review = state.json()['tasks'][0]['coding']['review']
        bypass = self.client.post('/coding/proposals/' + review, json={'approve': True}, headers=self.auth)
        self.assertEqual(bypass.status_code, 409)
        source.write_text('owner edit')
        conflict = self.change('POST', task_path + '/accept', state)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(source.read_text(), 'owner edit')
        source.write_text('before')
        accepted = self.change('POST', task_path + '/accept', state)
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(source.read_text(), 'after')
        self.assertFalse(other.exists())
        self.assertEqual((self.database.parent / 'new.py').read_text(), 'new module')
