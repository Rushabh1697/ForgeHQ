import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from forgehq.api import create_app
from forgehq.coding import CodingService
from forgehq.studio_jobs import StudioJobs

class StudioJobTests(unittest.TestCase):
    def test_preview_and_async_approval_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'hello.py'
            source.write_text('original', encoding='utf-8')
            (root / '.env').write_text('SECRET', encoding='utf-8')
            entered, release = threading.Event(), threading.Event()
            def generate(*args):
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('test release timed out')
                return 'proposed'
            auth = {'Authorization': 'Bearer ' + 'x' * 32}
            with TestClient(create_app(root / 'db.sqlite3', 'x' * 32), base_url='http://127.0.0.1') as client, patch('forgehq.coding.OllamaAdapter.generate', side_effect=generate):
                self.assertEqual(client.post('/coding/files', json={'folder': tmp}).status_code, 401)
                self.assertEqual(client.post('/coding/jobs', json={}).status_code, 401)
                self.assertEqual(client.get('/coding/jobs').status_code, 401)
                preview = client.post('/coding/files', headers=auth, json={'folder': tmp}).json()
                self.assertIn('hello.py', preview['files'])
                self.assertNotIn('.env', preview['files'])
                body = dict(folder=tmp, name='hello.py', instruction='change', model='test')
                response = client.post('/coding/jobs', headers=auth, json=body)
                self.assertEqual(response.status_code, 202)
                ident = response.json()['id']
                try:
                    self.assertTrue(entered.wait(3))
                    self.assertEqual(client.get('/coding/jobs/' + ident).status_code, 401)
                    self.assertEqual(client.get('/coding/jobs/' + ident, headers=auth).json()['status'], 'generating')
                    self.assertEqual(client.post('/coding/jobs', headers=auth, json=body).status_code, 409)
                    self.assertEqual(source.read_text(), 'original')
                finally:
                    release.set()
                for _ in range(100):
                    job = client.get('/coding/jobs/' + ident, headers=auth).json()
                    if job['status'] in ('ready', 'failed'):
                        break
                    time.sleep(.02)
                self.assertEqual(job['status'], 'ready', job)
                self.assertEqual(source.read_text(), 'original')
                self.assertIn('proposed', job['result']['diff'])
                shared = client.get('/coding/jobs', headers=auth).json()[0]
                self.assertEqual(shared['status'], 'reviewing')
                self.assertEqual(shared['folder'], tmp)
                self.assertNotIn('diff', shared)
                self.assertNotIn('result', shared)
                result = client.post('/coding/proposals/' + job['result']['id'], headers=auth, json={'approve': True})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(source.read_text(), 'proposed')
                self.assertEqual(client.get('/coding/jobs', headers=auth).json()[0]['status'], 'finished')
            service = CodingService(root / 'db.sqlite3')
            self.assertEqual(StudioJobs(service).get(ident)['status'], 'ready')

    def test_failed_and_interrupted_jobs(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            coding = CodingService(Path(tmp) / 'db.sqlite3')
            jobs = StudioJobs(coding)
            with patch.object(coding, 'propose', side_effect=ValueError('adapter unavailable')):
                job = jobs.start(SimpleNamespace(folder=tmp, name='', instruction='test', model='test'))
                for _ in range(100):
                    result = jobs.get(job['id'])
                    if result['status'] == 'failed':
                        break
                    time.sleep(.02)
            self.assertEqual(result['status'], 'failed')
            self.assertIn('adapter unavailable', result['error'])
            jobs.update(job['id'], status='generating')
            self.assertEqual(StudioJobs(coding).get(job['id'])['status'], 'interrupted')

    def test_preview_is_bounded_and_does_not_read_file_contents(self):
        from forgehq.coding import scan_project
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('a.py', 'b.py', 'c.py'):
                (Path(tmp) / name).write_text('sample', encoding='utf-8')
            with patch.object(Path, 'read_bytes', side_effect=AssertionError('Preview read content')):
                result = scan_project(tmp, max_tree_entries=2, preview_only=True)
            self.assertEqual(result['tree'], ['a.py', 'b.py'])
            self.assertTrue(result['truncated'])

    def test_single_office_page_and_legacy_redirect(self):
        from html.parser import HTMLParser
        class Ids(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = []
            def handle_starttag(self, tag, attrs):
                for name, value in attrs:
                    if name == 'id':
                        self.ids.append(value)
        with tempfile.TemporaryDirectory() as tmp:
            with TestClient(create_app(Path(tmp) / 'db.sqlite3', 'x' * 32), base_url='http://127.0.0.1') as client:
                redirect = client.get('/coding', follow_redirects=False)
                self.assertEqual(redirect.status_code, 307)
                self.assertEqual(redirect.headers['location'], '/#project-work')
                page = client.get('/').text
                parser = Ids()
                parser.feed(page)
                self.assertEqual(len(parser.ids), len(set(parser.ids)))
                self.assertIn('office-canvas', parser.ids)
                self.assertIn('coding-form', parser.ids)
                self.assertNotIn('studio-office', parser.ids)
