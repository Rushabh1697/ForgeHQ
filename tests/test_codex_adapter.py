import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from forgehq.codex_adapter import CodexAdapter
from forgehq.coding import CodingService, CodingCancelled


class CodexTests(unittest.TestCase):
    def test_structured_request_is_read_only_and_isolated(self):
        def launch(args, **kwargs):
            self.assertIn('read-only', args)
            self.assertIn('--ignore-user-config', args)
            self.assertIn('shell_tool', args)
            self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', args)
            self.assertEqual(kwargs['cwd'], args[args.index('--cd') + 1])
            prompt = kwargs['stdin'].read().decode()
            self.assertIn('old text', prompt)
            output = Path(args[args.index('--output-last-message') + 1])
            output.write_text(json.dumps({'file.py': 'new text', 'old.py': None}))
            return Mock(poll=Mock(return_value=0), returncode=0)
        with patch('forgehq.codex_adapter.executable', return_value='codex'), patch('forgehq.codex_adapter.subprocess.Popen', side_effect=launch):
            result = CodexAdapter().generate('codex', 'Edit/delete', 'files', {'file.py': 'old text', 'old.py': 'delete'})
        self.assertEqual(result, {'file.py': 'new text', 'old.py': None})

    def test_service_approval_still_required(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'app.py'
            path.write_text('original')
            service = CodingService(Path(folder) / 'reviews.sqlite3')
            with patch.object(CodexAdapter, 'generate', return_value='proposal'):
                review = service.propose(folder, 'app.py', 'Edit', 'codex')
            self.assertEqual(path.read_text(), 'original')
            service.decide(review['id'], True)
            self.assertEqual(path.read_text(), 'proposal')

    def test_cancelled_attempt_does_not_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            service = CodingService(Path(folder) / 'reviews.sqlite3')
            token = service.register_attempt('test')
            token.cancel()
            with service.active_token(token), patch('forgehq.codex_adapter.subprocess.Popen') as launch:
                with self.assertRaises(CodingCancelled):
                    CodexAdapter().generate('codex', 'Edit', 'file', 'original')
                launch.assert_not_called()

    def test_failed_cli_is_not_a_proposal(self):
        with patch('forgehq.codex_adapter.executable', return_value='codex'), patch('forgehq.codex_adapter.subprocess.Popen', return_value=Mock(poll=Mock(return_value=1), returncode=1)):
            with self.assertRaisesRegex(ValueError, 'sign-in'):
                CodexAdapter().generate('codex', 'Edit', 'file', 'original')

    def test_project_mode_schema_and_response(self):
        from forgehq.coding import PROJECT_MODE_NAME
        payload = {'summary': 'Updated', 'changes': [{'path': 'a.py', 'operation': 'edit', 'content': 'after'}]}

        def launch(args, **kwargs):
            schema = json.loads(Path(args[args.index('--output-schema') + 1]).read_text(encoding='utf-8'))
            self.assertIn('changes', schema['properties'])
            prompt = kwargs['stdin'].read().decode('utf-8')
            self.assertIn('project_tree', prompt)
            Path(args[args.index('--output-last-message') + 1]).write_text(json.dumps(payload), encoding='utf-8')
            return Mock(poll=Mock(return_value=0), returncode=0)

        with patch('forgehq.codex_adapter.executable', return_value='codex'), patch('forgehq.codex_adapter.subprocess.Popen', side_effect=launch):
            result = CodexAdapter().generate('codex', 'Edit', PROJECT_MODE_NAME, {'tree': ['a.py'], 'files': {'a.py': 'before'}, 'omitted_count': 0})
        self.assertEqual(result, payload)
