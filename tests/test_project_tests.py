import io
import sqlite3
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock, patch

from forgehq.coding import CodingService
from forgehq.project_tests import (
    DEFAULT_IMAGE, MAX_OUTPUT_BYTES, list_local_images, run_tests, snapshot,
    validate_command, validate_image,
)


class FakeAdapter:
    def __init__(self, output):
        self.output = output

    def generate(self, model, instruction, name, original):
        return self.output


class FakeStdout:
    def __init__(self, chunks, block_event=None):
        self._chunks = list(chunks)
        self._block_event = block_event
        self.closed = False

    def read(self, size=-1):
        if self._chunks:
            return self._chunks.pop(0)
        if self._block_event is not None:
            self._block_event.wait(5)
        return b''

    def close(self):
        self.closed = True


class ProjectTestsSuite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / 'reviews.sqlite3'
        self.src = self.root / 'app.py'
        self.src.write_bytes(b'def f():\n    return 1\n')
        self.other = self.root / 'old.py'
        self.other.write_bytes(b'remove me\n')

    def tearDown(self):
        self.tmp.cleanup()

    def make_review(self):
        service = CodingService(
            self.db,
            FakeAdapter({'app.py': 'def f():\n    return 2\n', 'old.py': None, 'new.py': 'x = 1\n'}),
        )
        return service.propose(str(self.root), 'app.py\n- old.py\n+ new.py', 'Update', 'local-model')

    def read_tar(self, archive: bytes) -> dict[str, bytes]:
        result = {}
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as tar:
            for member in tar.getmembers():
                result[member.name] = tar.extractfile(member).read()
        return result

    def test_validate_command(self):
        self.assertEqual(validate_command(['python', '-m', 'unittest']), ['python', '-m', 'unittest'])
        for bad in [[], 'python', [''], ['   '], ['python', 123], ['a'] * 31, ['a' * 1001], ['python', 'bad\x00arg']]:
            with self.assertRaises(ValueError):
                validate_command(bad)

    def test_snapshot_applies_changes_and_excludes_secrets(self):
        (self.root / '.git').mkdir()
        (self.root / '.git' / 'config').write_text('secret')
        (self.root / 'Secrets').mkdir()
        (self.root / 'Secrets' / 'token.txt').write_text('secret')
        (self.root / 'Credentials').mkdir()
        (self.root / 'Credentials' / 'key.json').write_text('secret')
        (self.root / '.env').write_text('API_KEY=1')
        (self.root / 'cert.pem').write_text('pem')
        (self.root / 'local.sqlite3-wal').write_bytes(b'wal')
        (self.root / 'keep.py').write_text('ok')

        archive = snapshot(
            self.root,
            [
                ('app.py', b'def f():\n    return 1\n', b'def f():\n    return 2\n'),
                ('old.py', b'remove me\n', None),
                ('new.py', None, b'created\n'),
            ],
        )
        entries = self.read_tar(archive)
        self.assertEqual(entries['app.py'], b'def f():\n    return 2\n')
        self.assertEqual(entries['new.py'], b'created\n')
        self.assertEqual(entries['keep.py'], b'ok')
        self.assertNotIn('old.py', entries)
        for excluded in ('.git/config', 'Secrets/token.txt', 'Credentials/key.json', '.env', 'cert.pem', 'local.sqlite3-wal'):
            self.assertNotIn(excluded, entries)

    def test_snapshot_rejects_stale_source_and_existing_create(self):
        with self.assertRaises(ValueError):
            snapshot(self.root, [('app.py', b'different', b'new')])
        with self.assertRaises(ValueError):
            snapshot(self.root, [('app.py', None, b'overwrite')])
        with self.assertRaises(ValueError):
            snapshot(self.root / 'missing-folder', [])

    def test_run_tests_passed_and_cleanup(self):
        review = self.make_review()
        proc = MagicMock()
        proc.stdout = FakeStdout([b'Ran 3 tests\nOK\n'])
        proc.returncode = 0
        proc.wait.return_value = 0
        captured_stdin = {}

        def fake_popen(args, stdin, stdout, stderr):
            captured_stdin['args'] = args
            captured_stdin['data'] = stdin.read()
            return proc

        with patch('forgehq.project_tests.subprocess.Popen', side_effect=fake_popen), \
             patch('forgehq.project_tests.subprocess.run') as cleanup:
            result = run_tests(self.db, review['id'], ['python', '-m', 'unittest'])

        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['exit_code'], 0)
        self.assertIn('OK', result['output'])
        self.assertIn('--network=none', captured_stdin['args'])
        self.assertIn('--read-only', captured_stdin['args'])
        entries = self.read_tar(captured_stdin['data'])
        self.assertEqual(entries['app.py'], b'def f():\n    return 2\n')
        self.assertNotIn('old.py', entries)
        self.assertEqual(entries['new.py'], b'x = 1\n')
        cleanup.assert_called_once()
        # Original workspace files remain untouched.
        self.assertEqual(self.src.read_text(encoding='utf-8'), 'def f():\n    return 1\n')
        self.assertTrue(self.other.exists())
        self.assertFalse((self.root / 'new.py').exists())

    def test_run_tests_failed_and_docker_unavailable(self):
        review = self.make_review()
        for rc, expected in [(1, 'failed'), (125, 'unavailable')]:
            proc = MagicMock()
            proc.stdout = FakeStdout([b'details'])
            proc.returncode = rc
            proc.wait.return_value = rc
            with patch('forgehq.project_tests.subprocess.Popen', return_value=proc), \
                 patch('forgehq.project_tests.subprocess.run'):
                result = run_tests(self.db, review['id'], ['python', '-m', 'unittest'])
            self.assertEqual(result['status'], expected)
            self.assertEqual(result['exit_code'], rc)

        with patch('forgehq.project_tests.subprocess.Popen', side_effect=FileNotFoundError('docker not found')):
            result = run_tests(self.db, review['id'], ['python', '-m', 'unittest'])
        self.assertEqual(result['status'], 'unavailable')
        self.assertIn('docker not found', result['output'])

    def test_run_tests_output_limit_and_timeout(self):
        review = self.make_review()
        big_proc = MagicMock()
        big_proc.stdout = FakeStdout([b'x' * (MAX_OUTPUT_BYTES + 1000)])
        big_proc.returncode = -9
        big_proc.wait.return_value = -9
        with patch('forgehq.project_tests.subprocess.Popen', return_value=big_proc), \
             patch('forgehq.project_tests.subprocess.run'):
            result = run_tests(self.db, review['id'], ['python', '-c', 'print(1)'])
        self.assertEqual(result['status'], 'output limit')
        self.assertEqual(len(result['output']), MAX_OUTPUT_BYTES)
        big_proc.kill.assert_called()

        slow_proc = MagicMock()
        slow_proc.stdout = FakeStdout([])
        slow_proc.returncode = -9
        killed = threading.Event()

        def slow_wait(timeout=None):
            if not killed.is_set():
                time.sleep(timeout or 0.05)
                raise subprocess.TimeoutExpired('docker', timeout or 0.05)
            return -9

        slow_proc.kill.side_effect = killed.set
        slow_proc.wait.side_effect = slow_wait
        with patch('forgehq.project_tests.TIMEOUT_SECONDS', 0.05), \
             patch('forgehq.project_tests.subprocess.Popen', return_value=slow_proc), \
             patch('forgehq.project_tests.subprocess.run'):
            result = run_tests(self.db, review['id'], ['python', '-c', 'pass'])
        self.assertEqual(result['status'], 'timed out')
        slow_proc.kill.assert_called_once()

    def test_run_tests_cancel_before_and_during_execution(self):
        review = self.make_review()
        pre_cancelled = threading.Event()
        pre_cancelled.set()
        with patch('forgehq.project_tests.subprocess.Popen') as popen:
            result = run_tests(self.db, review['id'], ['python', '-c', 'pass'], cancel_event=pre_cancelled)
        self.assertEqual(result['status'], 'cancelled')
        popen.assert_not_called()

        block = threading.Event()
        cancel = threading.Event()
        proc = MagicMock()
        proc.stdout = FakeStdout([], block_event=block)
        proc.returncode = -9

        def wait_side_effect(timeout=None):
            if not cancel.is_set():
                raise subprocess.TimeoutExpired('docker', timeout or 0.1)
            block.set()
            return -9

        proc.wait.side_effect = wait_side_effect
        threading.Timer(0.05, cancel.set).start()
        started = time.monotonic()
        with patch('forgehq.project_tests.subprocess.Popen', return_value=proc), \
             patch('forgehq.project_tests.subprocess.run') as cleanup:
            result = run_tests(self.db, review['id'], ['python', '-c', 'pass'], cancel_event=cancel)
        self.assertEqual(result['status'], 'cancelled')
        self.assertLess(time.monotonic() - started, 2.0)
        proc.kill.assert_called_once()
        cleanup.assert_called_once()

    def test_validate_image_and_list_local_images(self):
        self.assertEqual(validate_image(None), DEFAULT_IMAGE)
        self.assertEqual(validate_image('my-app/tests:3.12'), 'my-app/tests:3.12')
        self.assertEqual(
            validate_image('python@sha256:' + 'a' * 64),
            'python@sha256:' + 'a' * 64,
        )
        for bad in ['', '   ', '-v', 'bad image:1', 'img;rm -rf /', 'img:latest extra', 'a' * 201, 'python@sha256:short', 123]:
            with self.assertRaises(ValueError):
                validate_image(bad)

        ok = subprocess.CompletedProcess(
            args=['docker', 'images'],
            returncode=0,
            stdout='my-app:1\n<none>:<none>\npython:3.12-slim\nmy-app:1\nbad image:x\n',
            stderr='',
        )
        with patch('forgehq.project_tests.subprocess.run', return_value=ok):
            listed = list_local_images()
        self.assertTrue(listed['available'])
        self.assertEqual(listed['images'], ['python:3.12-slim', 'my-app:1'])

        with patch('forgehq.project_tests.subprocess.run', side_effect=FileNotFoundError('no docker')):
            unavailable = list_local_images()
        self.assertFalse(unavailable['available'])
        self.assertEqual(unavailable['default'], DEFAULT_IMAGE)
        self.assertEqual(unavailable['images'], [])

    def test_run_tests_uses_validated_custom_image(self):
        review = self.make_review()
        with self.assertRaises(ValueError):
            run_tests(self.db, review['id'], ['python', '-m', 'unittest'], image='--privileged')

        proc = MagicMock()
        proc.stdout = FakeStdout([b'OK\n'])
        proc.returncode = 0
        proc.wait.return_value = 0
        captured = {}

        def fake_popen(args, stdin, stdout, stderr):
            captured['args'] = args
            return proc

        with patch('forgehq.project_tests.subprocess.Popen', side_effect=fake_popen), \
             patch('forgehq.project_tests.subprocess.run'):
            result = run_tests(self.db, review['id'], ['python', '-m', 'unittest'], image='forgehq-deps:py312')

        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['image'], 'forgehq-deps:py312')
        self.assertIn('--pull=never', captured['args'])
        self.assertIn('forgehq-deps:py312', captured['args'])

    def test_run_tests_requires_pending_review(self):
        review = self.make_review()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE coding_reviews SET status='applied' WHERE id=?", (review['id'],))
        with self.assertRaises(ValueError):
            run_tests(self.db, review['id'], ['python', '-m', 'unittest'])
