import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from forgehq.antigravity_adapter import AntigravityAdapter
from forgehq.coding import CodingService, CodingCancelled


class AntigravityTests(unittest.TestCase):
    def test_strict_isolated_structured_generation(self):
        def launch(args, **kwargs):
            self.assertIn('--no-server', args)
            self.assertIn('--sandbox', args)
            self.assertNotIn('--dangerously-skip-permissions', args)
            settings = json.loads(args[args.index('--settings') + 1])
            self.assertEqual(settings['toolPermission'], 'strict')
            self.assertFalse(settings['allowNonWorkspaceAccess'])
            message = json.loads(kwargs['stdin'].read())
            self.assertIn('original', message['message']['content'])
            kwargs['stdout'].write(json.dumps({'event': 'result', 'result': {'status': 'SUCCESS', 'structured_output': {'file.py': 'changed', 'old.py': None}}}).encode())
            return Mock(poll=Mock(return_value=0), returncode=0)
        with patch('forgehq.antigravity_adapter.shutil.which', return_value='agy'), patch('forgehq.antigravity_adapter.subprocess.Popen', side_effect=launch):
            result = AntigravityAdapter().generate('antigravity', 'Edit', 'files', {'file.py': 'original', 'old.py': 'old'})
        self.assertEqual(result, {'file.py': 'changed', 'old.py': None})

    def test_approval_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'app.py'
            source.write_text('original')
            service = CodingService(Path(folder) / 'reviews.sqlite3')
            with patch.object(AntigravityAdapter, 'generate', return_value='changed'):
                review = service.propose(folder, 'app.py', 'Edit', 'antigravity')
            self.assertEqual(source.read_text(), 'original')
            service.decide(review['id'], True)
            self.assertEqual(source.read_text(), 'changed')

    def test_failure_is_not_a_proposal(self):
        with patch('forgehq.antigravity_adapter.shutil.which', return_value='agy'), patch('forgehq.antigravity_adapter.subprocess.Popen', return_value=Mock(poll=Mock(return_value=1), returncode=1)):
            with self.assertRaisesRegex(ValueError, 'sign-in'):
                AntigravityAdapter().generate('antigravity', 'Edit', 'file', 'original')

    def test_cancellation_before_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            service = CodingService(Path(folder) / 'reviews.sqlite3')
            token = service.register_attempt('test')
            token.cancel()
            with service.active_token(token), patch('forgehq.antigravity_adapter.subprocess.Popen') as launch:
                with self.assertRaises(CodingCancelled):
                    AntigravityAdapter().generate('antigravity', 'Edit', 'file', 'original')
                launch.assert_not_called()
