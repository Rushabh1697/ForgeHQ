import tempfile
import unittest
from pathlib import Path
from forgehq.coding import CodingService, selected_file


class Adapter:
    def generate(self, model, instruction, name, original):
        return original.replace('return 1', 'return 2')


class CodingTests(unittest.TestCase):
    def interrupted_review(self):
        from unittest.mock import Mock, patch
        import os
        other = self.root / 'other.py'
        other.write_text('second')
        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {'app.py': 'changed', 'other.py': 'changed second'}
        review = self.service.propose(str(self.root), 'app.py\nother.py', 'Edit', 'test')
        replace = os.replace
        calls = 0
        def crash(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise SystemExit('simulated process interruption')
            return replace(source, target)
        with patch('forgehq.coding.os.replace', side_effect=crash):
            with self.assertRaises(SystemExit):
                self.service.decide(review['id'], True)
        self.service = CodingService(self.root / 'reviews.sqlite', Adapter())
        self.assertTrue(self.service.interrupted(review['id']))
        return review

    def test_recovery_completes_after_restart(self):
        review = self.interrupted_review()
        self.service.recover(review['id'], 'finish')
        self.assertEqual(self.file.read_text(), 'changed')
        self.assertEqual((self.root / 'other.py').read_text(), 'changed second')
        self.assertFalse(self.service.interrupted(review['id']))

    def test_recovery_restores_and_requires_new_approval(self):
        review = self.interrupted_review()
        self.service.recover(review['id'], 'restore')
        self.assertIn('return 1', self.file.read_text())
        self.assertEqual((self.root / 'other.py').read_text(), 'second')
        self.assertFalse(self.service.interrupted(review['id']))
        self.service.decide(review['id'], True)
        self.assertEqual(self.file.read_text(), 'changed')

    def test_recovery_preserves_external_edits(self):
        review = self.interrupted_review()
        self.file.write_text('external edit')
        with self.assertRaises(ValueError):
            self.service.recover(review['id'], 'finish')
        self.assertEqual(self.file.read_text(), 'external edit')
        self.assertEqual((self.root / 'other.py').read_text(), 'second')

    def test_pending_proposal_cannot_recover_without_approval(self):
        review = self.propose()
        with self.assertRaises(ValueError):
            self.service.recover(review['id'], 'finish')

    def test_hard_process_exit_after_replace(self):
        import subprocess
        import sys
        review = self.propose()
        script = '''
import os, sys
from unittest.mock import patch
from forgehq.coding import CodingService
service = CodingService(sys.argv[1])
replace = os.replace
def crash(source, target):
    replace(source, target)
    os._exit(17)
with patch('forgehq.coding.os.replace', side_effect=crash):
    service.decide(sys.argv[2], True)
'''
        result = subprocess.run([sys.executable, '-B', '-c', script, str(self.root / 'reviews.sqlite'), review['id']])
        self.assertEqual(result.returncode, 17)
        service = CodingService(self.root / 'reviews.sqlite')
        self.assertTrue(service.interrupted(review['id']))
        service.recover(review['id'], 'restore')
        self.assertIn('return 1', self.file.read_text())

    def mixed_review(self):
        from unittest.mock import Mock
        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {'app.py': None, 'created.py': 'new content'}
        return self.service.propose(str(self.root), '- app.py\n+ created.py', 'Replace the module', 'test')

    def test_create_delete_review_and_approval(self):
        review = self.mixed_review()
        self.assertIn('DELETE app.py', review['diff'])
        self.assertIn('CREATE created.py', review['diff'])
        self.assertTrue(self.file.exists())
        self.assertFalse((self.root / 'created.py').exists())
        self.service.decide(review['id'], True)
        self.assertFalse(self.file.exists())
        self.assertEqual((self.root / 'created.py').read_text(), 'new content')

    def test_create_conflict_blocks_deletion(self):
        review = self.mixed_review()
        (self.root / 'created.py').write_text('owner content')
        with self.assertRaises(ValueError):
            self.service.decide(review['id'], True)
        self.assertTrue(self.file.exists())
        self.assertEqual((self.root / 'created.py').read_text(), 'owner content')

    def test_create_failure_restores_deleted_file(self):
        from unittest.mock import patch
        review = self.mixed_review()
        before = self.file.read_bytes()
        with patch('forgehq.coding.publish_new', side_effect=OSError('create failed')):
            with self.assertRaises(OSError):
                self.service.decide(review['id'], True)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertFalse((self.root / 'created.py').exists())

    def test_reject_create_delete(self):
        review = self.mixed_review()
        self.service.decide(review['id'], False)
        self.assertTrue(self.file.exists())
        self.assertFalse((self.root / 'created.py').exists())

    def test_create_path_validation(self):
        from forgehq.coding import selections
        for name in ['+ ../outside.py', '+ .env', '+ app.py', '+ missing/child.py', '- missing.py', '+ C:/outside.py']:
            with self.assertRaises(ValueError):
                selections(str(self.root), name)

    def test_multiple_files_share_context_and_stale_check(self):
        from unittest.mock import Mock
        other = self.root / 'other.py'
        other.write_text('second')
        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {'app.py': 'new first', 'other.py': 'new second'}
        review = self.service.propose(str(self.root), 'app.py\nother.py', 'Update both', 'test')
        self.assertEqual(set(self.service.adapter.generate.call_args.args[3]), {'app.py', 'other.py'})
        self.assertIn('other.py', review['diff'])
        other.write_text('owner edit')
        with self.assertRaises(ValueError):
            self.service.decide(review['id'], True)
        self.assertIn('return 1', self.file.read_text())
        other.write_text('second')
        self.service.decide(review['id'], True)
        self.assertEqual(self.file.read_text(), 'new first')
        self.assertEqual(other.read_text(), 'new second')

    def test_multi_file_write_failure_rolls_back(self):
        from unittest.mock import Mock, patch
        import os
        other = self.root / 'other.py'
        other.write_text('second')
        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {'app.py': 'new first', 'other.py': 'new second'}
        review = self.service.propose(str(self.root), 'app.py\nother.py', 'Update both', 'test')
        replace = os.replace
        count = 0
        def fail_second(source, target):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError('write failed')
            return replace(source, target)
        with patch('forgehq.coding.os.replace', side_effect=fail_second):
            with self.assertRaises(OSError):
                self.service.decide(review['id'], True)
        self.assertIn('return 1', self.file.read_text())
        self.assertEqual(other.read_text(), 'second')

    def test_unselected_model_file_rejected(self):
        from unittest.mock import Mock
        other = self.root / 'other.py'
        other.write_text('second')
        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {'app.py': 'new', 'escape.py': 'unexpected'}
        with self.assertRaises(ValueError):
            self.service.propose(str(self.root), 'app.py\nother.py', 'Update', 'test')
        with self.assertRaises(ValueError):
            self.service.propose(str(self.root), 'app.py\napp.py', 'Update', 'test')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root / 'app.py'
        self.file.write_text('def answer():\n    return 1\n')
        self.service = CodingService(self.root / 'reviews.sqlite', Adapter())

    def propose(self):
        return self.service.propose(str(self.root), 'app.py', 'Return two', 'test')

    def test_explicit_approval_and_single_use(self):
        review = self.propose()
        self.assertIn('return 1', self.file.read_text())
        self.assertIn('+    return 2', review['diff'])
        self.service.decide(review['id'], True)
        self.assertIn('return 2', self.file.read_text())
        with self.assertRaises(ValueError):
            self.service.decide(review['id'], True)

    def test_reject_and_persistence(self):
        review = self.propose()
        CodingService(self.root / 'reviews.sqlite', Adapter()).decide(review['id'], False)
        self.assertIn('return 1', self.file.read_text())

    def test_stale_review_preserves_edits(self):
        review = self.propose()
        self.file.write_text('owner edits')
        with self.assertRaises(ValueError):
            self.service.decide(review['id'], True)
        self.assertEqual(self.file.read_text(), 'owner edits')

    def test_paths(self):
        for name in ['../app.py', '.env', '.git/config', 'C:/escape.py', 'secrets/key', 'key.pem']:
            with self.assertRaises(ValueError):
                selected_file(str(self.root), name)

    def test_api_requires_session(self):
        from fastapi.testclient import TestClient
        from forgehq.api import create_app
        with TestClient(create_app(self.root / 'api.sqlite', 'x' * 32), base_url='http://127.0.0.1') as client:
            self.assertEqual(client.get('/coding').status_code, 200)
            self.assertEqual(client.post('/coding/proposals', json={}).status_code, 401)
            response = client.post('/coding/proposals/missing', json={'approve': True}, headers={'Authorization': 'Bearer ' + 'x' * 32})
            self.assertEqual(response.status_code, 409)

    def test_failed_generation_preserves_original(self):
        from unittest.mock import Mock
        self.service.adapter = Mock()
        self.service.adapter.generate.side_effect = TimeoutError('model timed out')
        with self.assertRaises(TimeoutError):
            self.propose()
        self.assertIn('return 1', self.file.read_text())

    def test_hard_link_rejected(self):
        import os
        os.link(self.file, self.root / 'linked.py')
        with self.assertRaises(ValueError):
            self.propose()

    def test_ollama_streaming_and_cancellation(self):
        import http.client
        import http.server
        import json
        import threading
        import time
        from unittest.mock import patch
        from forgehq.coding import CodingCancelled, OllamaAdapter

        mode = {'cancel': False}
        started = threading.Event()
        release = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                body = json.dumps({'models': [{'name': 'local:test', 'size': 2_000_000}]}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                self.rfile.read(length)
                self.send_response(200)
                self.send_header('Content-Type', 'application/x-ndjson')
                self.end_headers()
                chunks = [
                    json.dumps({'message': {'content': '{"content":'}, 'done': False}) + '\n',
                    json.dumps({'message': {'content': ' "ok"}'}, 'done': True}) + '\n',
                ]
                try:
                    self.wfile.write(chunks[0].encode())
                    self.wfile.flush()
                    if mode['cancel']:
                        started.set()
                        release.wait(5)
                    self.wfile.write(chunks[1].encode())
                    self.wfile.flush()
                except OSError:
                    pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        real_conn = http.client.HTTPConnection
        try:
            def local_conn(host, _port=None, *args, **kwargs):
                return real_conn('127.0.0.1', port, *args, **kwargs)

            adapter = OllamaAdapter()
            service = CodingService(self.root / 'stream.sqlite', adapter)
            with patch('forgehq.coding.http.client.HTTPConnection', side_effect=local_conn):
                result = adapter.generate('local:test', 'Edit', 'app.py', 'before')
                self.assertEqual(result, 'ok')

                mode['cancel'] = True
                token = service.register_attempt('a' * 32)
                outcome = {}

                def run():
                    try:
                        with service.active_token(token):
                            adapter.generate('local:test', 'Edit', 'app.py', 'before')
                    except Exception as exc:
                        outcome['error'] = exc

                worker = threading.Thread(target=run)
                worker.start()
                self.assertTrue(started.wait(2))
                t0 = time.monotonic()
                self.assertTrue(service.cancel_attempt('a' * 32))
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive())
                self.assertLess(time.monotonic() - t0, 1.5)
                self.assertIsInstance(outcome.get('error'), CodingCancelled)
                release.set()
        finally:
            release.set()
            server.shutdown()
            server.server_close()

    def test_ollama_rejects_cloud_and_remote_models(self):
        import http.client
        import http.server
        import json
        import threading
        from unittest.mock import patch
        from forgehq.coding import OllamaAdapter

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                body = json.dumps({'models': [
                    {'name': 'remote:7b', 'size': 2_000_000, 'remote_host': 'https://example.invalid'},
                    {'name': 'my-cloud:7b', 'size': 2_000_000},
                ]}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        real_conn = http.client.HTTPConnection
        try:
            with patch('forgehq.coding.http.client.HTTPConnection', side_effect=lambda h, p=None, *a, **kw: real_conn('127.0.0.1', port, *a, **kw)):
                adapter = OllamaAdapter()
                for model in ('remote:7b', 'my-cloud:7b', 'missing:1b'):
                    with self.assertRaises(ValueError):
                        adapter.generate(model, 'Edit', 'app.py', 'x')
        finally:
            server.shutdown()
            server.server_close()

    def test_whole_folder_scan_propose_apply_and_errors(self):
        from unittest.mock import Mock
        from forgehq.coding import PROJECT_MODE_NAME, adapter_label, scan_project

        project = self.root / 'proj'
        (project / 'src').mkdir(parents=True)
        (project / 'node_modules' / 'pkg').mkdir(parents=True)
        (project / '.git').mkdir()
        (project / 'src' / 'app.py').write_bytes(b'print("hi")\n')
        (project / 'src' / 'old.py').write_bytes(b'remove me\n')
        (project / 'README.md').write_bytes(b'# Demo\n')
        (project / 'node_modules' / 'pkg' / 'index.js').write_bytes(b'ignored')
        (project / '.git' / 'config').write_bytes(b'secret')
        (project / '.env').write_bytes(b'SECRET=1')
        (project / 'package-lock.json').write_bytes(b'{}')
        (project / 'logo.png').write_bytes(b'\x89PNG\x00\x01')

        scanned = scan_project(project)
        self.assertIn('README.md', scanned['files'])
        self.assertIn('src/app.py', scanned['files'])
        self.assertIn('src/old.py', scanned['files'])
        for skipped in ('node_modules/pkg/index.js', '.git/config', '.env', 'package-lock.json', 'logo.png'):
            self.assertNotIn(skipped, scanned['files'])
            self.assertNotIn(skipped, scanned['tree'])

        self.assertEqual(adapter_label('antigravity'), 'Antigravity CLI')
        self.assertEqual(adapter_label('antigravity:pro'), 'Antigravity CLI')
        self.assertEqual(adapter_label('codex'), 'Codex CLI')
        self.assertEqual(adapter_label('qwen3.5:4b'), 'local Ollama')

        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {
            'summary': 'Updated greeting, removed old module, added helper.',
            'changes': [
                {'path': 'src/app.py', 'operation': 'edit', 'content': 'print("hello")\n'},
                {'path': 'src/old.py', 'operation': 'delete', 'content': None},
                {'path': 'src/helper.py', 'operation': 'create', 'content': 'X = 1\n'},
            ],
        }
        review = self.service.propose(str(project), '', 'Update greeting', 'test-local')
        self.assertEqual(self.service.adapter.generate.call_args.args[2], PROJECT_MODE_NAME)
        self.assertEqual(review['status'], 'pending')
        self.assertIn('Updated greeting', review['summary'])
        self.assertIn('EDIT src/app.py', review['diff'])
        self.assertIn('DELETE src/old.py', review['diff'])
        self.assertIn('CREATE src/helper.py', review['diff'])
        self.assertNotIn('README.md', review['diff'])
        # Nothing written before approval.
        self.assertEqual((project / 'src' / 'app.py').read_bytes(), b'print("hi")\n')
        self.assertTrue((project / 'src' / 'old.py').exists())
        self.assertFalse((project / 'src' / 'helper.py').exists())

        self.service.decide(review['id'], True)
        self.assertEqual((project / 'src' / 'app.py').read_bytes(), b'print("hello")\n')
        self.assertFalse((project / 'src' / 'old.py').exists())
        self.assertEqual((project / 'src' / 'helper.py').read_bytes(), b'X = 1\n')

        self.service.adapter.generate.return_value = {'summary': 'Already up to date', 'changes': []}
        noop = self.service.propose(str(project), '', 'Check', 'test-local')
        self.assertEqual(noop['status'], 'no_changes')
        self.assertIsNone(noop['id'])

        # Editing an unscanned/secret path is rejected.
        self.service.adapter.generate.return_value = {
            'summary': 'Bad',
            'changes': [{'path': '.env', 'operation': 'edit', 'content': 'HACK=1'}],
        }
        with self.assertRaises(ValueError):
            self.service.propose(str(project), '', 'Hack', 'test-local')

    def test_api_error_names_selected_adapter(self):
        from fastapi.testclient import TestClient
        from forgehq.api import create_app

        project = self.root / 'api-proj'
        project.mkdir()
        (project / 'app.py').write_text('x = 1\n')
        with TestClient(create_app(self.root / 'api2.sqlite', 'x' * 32), base_url='http://127.0.0.1') as client:
            auth = {'Authorization': 'Bearer ' + 'x' * 32}
            for model, expected in [('antigravity', 'Antigravity CLI'), ('codex', 'Codex CLI'), ('qwen3.5:4b', 'local Ollama')]:
                resp = client.post(
                    '/coding/proposals',
                    headers=auth,
                    json={'folder': str(project), 'name': str(project), 'instruction': 'Edit', 'model': model},
                )
                self.assertEqual(resp.status_code, 400)
                self.assertIn(expected, resp.json()['detail'])
                if model != 'qwen3.5:4b':
                    self.assertNotIn('Ollama', resp.json()['detail'])

    def test_whole_folder_creates_nested_subfolder_and_skips_wrappers(self):
        from unittest.mock import Mock
        from forgehq.coding import scan_project

        project = self.root / 'flutter-app'
        (project / 'android').mkdir(parents=True)
        (project / 'lib').mkdir(parents=True)
        (project / 'lib' / 'main.dart').write_bytes(b'void main() {}\n')
        (project / 'pubspec.lock').write_bytes(b'lock')
        (project / 'android' / 'local.properties').write_bytes(b'sdk.dir=C:/sdk')
        (project / 'android' / 'gradlew').write_bytes(b'#!/bin/sh')
        (project / 'app.iml').write_bytes(b'<module/>')

        scanned = scan_project(project)
        self.assertEqual(list(scanned['files']), ['lib/main.dart'])

        self.service.adapter = Mock()
        self.service.adapter.generate.return_value = {
            'summary': 'Added nested test file',
            'changes': [{'path': 'apps/receiver/test/audio.test.ts', 'operation': 'create', 'content': 'export {};\n'}],
        }
        review = self.service.propose(str(project), '', 'Add test', 'test-local')
        self.assertFalse((project / 'apps').exists())
        self.service.decide(review['id'], True)
        self.assertEqual((project / 'apps' / 'receiver' / 'test' / 'audio.test.ts').read_bytes(), b'export {};\n')
