"""Durable studio job status. Proposals still require separate approval."""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing


class StudioJobs:
    def __init__(self, coding):
        self.coding = coding
        self.lock = threading.Lock()
        with closing(sqlite3.connect(coding.database)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS studio_jobs (id TEXT PRIMARY KEY, data TEXT)')
            for ident, raw in db.execute('SELECT id,data FROM studio_jobs').fetchall():
                data = json.loads(raw)
                if data['status'] in ('queued', 'reading', 'generating', 'validating'):
                    data.update(status='interrupted', error='Server restarted. Check saved proposals before retrying.')
                    db.execute('UPDATE studio_jobs SET data=? WHERE id=?', (json.dumps(data), ident))

    def get(self, ident):
        with closing(sqlite3.connect(self.coding.database)) as db:
            row = db.execute('SELECT data FROM studio_jobs WHERE id=?', (ident,)).fetchone()
        if not row:
            raise KeyError(ident)
        return json.loads(row[0])

    def update(self, ident, **changes):
        data = self.get(ident)
        data.update(changes, updated=time.time())
        with closing(sqlite3.connect(self.coding.database)) as db, db:
            db.execute('UPDATE studio_jobs SET data=? WHERE id=?', (json.dumps(data), ident))

    def start(self, body):
        if not self.lock.acquire(blocking=False):
            raise ValueError('A studio job is already running. Wait for it to finish.')
        ident = uuid.uuid4().hex
        data = dict(id=ident, status='queued', started=time.time(), model=body.model)
        try:
            with closing(sqlite3.connect(self.coding.database)) as db, db:
                db.execute('INSERT INTO studio_jobs VALUES (?,?)', (ident, json.dumps(data)))
            threading.Thread(target=self.run, args=(ident, body), daemon=True).start()
        except Exception:
            self.lock.release()
            raise
        return data

    def run(self, ident, body):
        try:
            result = self.coding.propose(body.folder, body.name, body.instruction, body.model,
                                         progress=lambda stage: self.update(ident, status=stage))
            self.update(ident, status='ready', result=result)
        except Exception as error:
            self.update(ident, status='failed', error=str(error))
        finally:
            self.lock.release()
