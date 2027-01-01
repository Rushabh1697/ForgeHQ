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

    def test_antigravity_dispatch_review_approval(self):
        self.adapter_model = 'antigravity'
        self.adapter_target = 'forgehq.antigravity_adapter.AntigravityAdapter.generate'
        self.test_dispatch_review_approval()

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
            'folder': str(source.parent), 'file': source.name + '\n- ' + other.name + '\n+ new.py', 'model': getattr(self, 'adapter_model', 'codex'),
        })
        self.assertEqual(task.status_code, 201, task.text)
        task_path = path + '/tasks/' + task.json()['task_id']
        with patch(getattr(self, 'adapter_target', 'forgehq.codex_adapter.CodexAdapter.generate'), return_value={'source.py': 'after', 'other.py': None, 'new.py': 'new module'}) as model:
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

    def test_command_validation_and_result_attachment(self):
        source = self.database.parent / 'calc.py'
        source.write_text('value = 1\n')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 2})

        non_coding = self.change('POST', path + '/tasks', quota, {
            'title': 'Sim', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'test_command': ['python', '-m', 'unittest'],
        })
        self.assertEqual(non_coding.status_code, 400)

        empty_cmd = self.change('POST', path + '/tasks', quota, {
            'title': 'Bad', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
            'test_command': [],
        })
        self.assertEqual(empty_cmd.status_code, 400)

        task = self.change('POST', path + '/tasks', quota, {
            'title': 'Update calc', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
            'test_command': ['python', '-m', 'unittest'],
        })
        self.assertEqual(task.status_code, 201, task.text)
        fake_result = {'status': 'passed', 'exit_code': 0, 'output': 'OK\n', 'command': ['python', '-m', 'unittest']}
        with patch('forgehq.coding.OllamaAdapter.generate', return_value='value = 2\n'), \
             patch('forgehq.project_tests.run_tests', return_value=fake_result) as runner:
            started = self.change('POST', path + '/start', task)
            self.assertEqual(started.status_code, 200)
            for _ in range(100):
                state = self.client.get(path + '/state', headers=self.auth)
                if state.json()['tasks'][0]['state'] == 'reviewing':
                    break
                time.sleep(0.01)
            self.assertEqual(state.json()['tasks'][0]['state'], 'reviewing')
            self.assertEqual(runner.call_count, 1)
            self.assertIsNotNone(runner.call_args.kwargs.get('cancel_event'))
        recorded = state.json()['tasks'][0]
        self.assertEqual(recorded['tests']['status'], 'passed')
        self.assertEqual(recorded['coding']['test_command'], ['python', '-m', 'unittest'])

    def test_custom_test_image_validation_and_forwarding(self):
        source = self.database.parent / 'deps.py'
        source.write_text('value = 1\n')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 2})

        missing_cmd = self.change('POST', path + '/tasks', quota, {
            'title': 'No cmd', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
            'test_image': 'deps:py312',
        })
        self.assertEqual(missing_cmd.status_code, 400)

        bad_image = self.change('POST', path + '/tasks', quota, {
            'title': 'Bad img', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
            'test_command': ['python', '-m', 'unittest'], 'test_image': 'bad image:latest',
        })
        self.assertEqual(bad_image.status_code, 400)

        task = self.change('POST', path + '/tasks', quota, {
            'title': 'With image', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
            'test_command': ['python', '-m', 'unittest'], 'test_image': 'deps:py312',
        })
        self.assertEqual(task.status_code, 201, task.text)
        fake_result = {'status': 'passed', 'exit_code': 0, 'output': 'OK\n', 'image': 'deps:py312'}
        with patch('forgehq.coding.OllamaAdapter.generate', return_value='value = 2\n'), \
             patch('forgehq.project_tests.run_tests', return_value=fake_result) as runner:
            started = self.change('POST', path + '/start', task)
            self.assertEqual(started.status_code, 200)
            for _ in range(100):
                state = self.client.get(path + '/state', headers=self.auth)
                if state.json()['tasks'][0]['state'] == 'reviewing':
                    break
                time.sleep(0.01)
            self.assertEqual(state.json()['tasks'][0]['state'], 'reviewing')
            self.assertEqual(runner.call_args.kwargs.get('image'), 'deps:py312')
        recorded = state.json()['tasks'][0]
        self.assertEqual(recorded['coding']['test_image'], 'deps:py312')
        self.assertEqual(recorded['tests']['image'], 'deps:py312')

    def test_whole_folder_office_coding_task(self):
        folder = self.database.parent / 'whole-project'
        folder.mkdir()
        src = folder / 'main.py'
        src.write_bytes(b'x = 1\n')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 2})
        task = self.change('POST', path + '/tasks', quota, {
            'title': 'Bump x to 2', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(folder), 'model': 'test-local',
        })
        self.assertEqual(task.status_code, 201, task.text)
        proposal = {'summary': 'Bumped x', 'changes': [{'path': 'main.py', 'operation': 'edit', 'content': 'x = 2\n'}]}
        with patch('forgehq.coding.OllamaAdapter.generate', return_value=proposal):
            started = self.change('POST', path + '/start', task)
            self.assertEqual(started.status_code, 200)
            for _ in range(100):
                state = self.client.get(path + '/state', headers=self.auth)
                if state.json()['tasks'][0]['state'] == 'reviewing':
                    break
                time.sleep(0.01)
            self.assertEqual(state.json()['tasks'][0]['state'], 'reviewing')
        self.assertEqual(src.read_bytes(), b'x = 1\n')
        self.assertIn('EDIT main.py', state.json()['tasks'][0]['diff'])
        accepted = self.change('POST', path + '/tasks/' + task.json()['task_id'] + '/accept', state)
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(src.read_bytes(), b'x = 2\n')

    def test_emergency_stop_cancels_in_flight_coding(self):
        import threading
        from forgehq.coding import CodingCancelled, _ACTIVE_TOKEN

        source = self.database.parent / 'stop.py'
        source.write_text('original')
        project = self.create()
        path = '/projects/' + project.json()['project_id']
        quota = self.change('PUT', path + '/quotas/openai', project, {'remaining': 2})
        task = self.change('POST', path + '/tasks', quota, {
            'title': 'Edit', 'capability': 'plan', 'preferred': project.json()['manager_id'],
            'folder': str(source.parent), 'file': source.name, 'model': 'test-local',
        })
        entered, observed = threading.Event(), {}

        def generate(*args):
            token = getattr(_ACTIVE_TOKEN, 'token', None)
            observed['token'] = token
            entered.set()
            token.event.wait(5)
            observed['cancelled'] = token.is_set
            raise CodingCancelled('stopped')

        with patch('forgehq.coding.OllamaAdapter.generate', side_effect=generate):
            started = self.change('POST', path + '/start', task)
            self.assertTrue(entered.wait(2))
            stopped = self.change('POST', path + '/emergency-stop', started)
            self.assertEqual(stopped.status_code, 200)
            time.sleep(0.2)
        self.assertTrue(observed.get('cancelled'))
        state = self.client.get(path + '/state', headers=self.auth).json()
        self.assertEqual(state['tasks'][0]['state'], 'checkpointed')
        self.assertEqual(source.read_text(), 'original')
