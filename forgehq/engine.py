"""Deterministic, offline-only scheduler. No provider calls, commands or file writes by workers."""
from __future__ import annotations
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

CAPABILITIES = {
    "ChatGPT": {"manage", "plan", "review", "research", "write"},
    "Gemini": {"manage", "plan", "review", "research", "write"},
    "Antigravity": {"manage", "plan", "review", "code", "test"},
    "Codex": {"manage", "plan", "review", "code", "test"},
    "Claude": {"plan", "review", "research", "write"},
    "Qwen": {"summarize", "classify", "write"},
}
GROUPS = {"ChatGPT": "openai", "Codex": "openai", "Gemini": "google",
          "Antigravity": "google", "Claude": "anthropic", "Qwen": "local"}
TERMINAL = {"completed", "cancelled", "failed"}
class PolicyError(ValueError): pass

def uid(): return uuid.uuid4().hex
def make_json(v): return json.dumps(v, ensure_ascii=False, sort_keys=True)

class Engine:
    def __init__(self, path: str | Path, *, initialize=True):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        if not initialize:
            return
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,goal TEXT NOT NULL,
           manager TEXT NOT NULL,paused INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS employees(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),
           name TEXT NOT NULL,provider TEXT NOT NULL,role TEXT NOT NULL,group_id TEXT NOT NULL,manager TEXT,
           capabilities TEXT NOT NULL, UNIQUE(project,name));
        CREATE TABLE IF NOT EXISTS quotas(group_id TEXT PRIMARY KEY,remaining INTEGER,source TEXT NOT NULL,
           observed REAL NOT NULL CHECK(observed>=0),CHECK(remaining IS NULL OR remaining>=0));
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),title TEXT NOT NULL,
           capability TEXT NOT NULL,preferred TEXT NOT NULL REFERENCES employees(id),fallbacks TEXT NOT NULL,dependencies TEXT NOT NULL,
           criteria TEXT NOT NULL,state TEXT NOT NULL,assignee TEXT REFERENCES employees(id),attempt TEXT,
           lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, result TEXT, checkpoint TEXT,reason TEXT);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL,
           kind TEXT NOT NULL,task TEXT,payload TEXT NOT NULL,at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS events_project_seq ON events(project, seq);
        """)
    def close(self): self.db.close()
    @contextmanager
    def tx(self):
        nested = self.db.in_transaction
        self.db.execute("SAVEPOINT engine_write" if nested else "BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("RELEASE engine_write" if nested else "COMMIT")
        except BaseException:
            if nested:
                self.db.execute("ROLLBACK TO engine_write")
                self.db.execute("RELEASE engine_write")
            else:
                self.db.execute("ROLLBACK")
            raise
    def event(self, project, kind, task=None, **payload):
        self.db.execute("INSERT INTO events(project,kind,task,payload,at) VALUES(?,?,?,?,?)",
                        (project,kind,task,make_json(payload),time.time()))
    def project(self, project):
        r = self.db.execute("SELECT * FROM projects WHERE id=?",(project,)).fetchone()
        if not r: raise PolicyError("Unknown project")
        return r
    def employee(self, project, employee):
        r = self.db.execute("SELECT * FROM employees WHERE project=? AND id=?",(project,employee)).fetchone()
        if not r: raise PolicyError("Employee must belong to project")
        return r
    def task(self, project, task):
        r = self.db.execute("SELECT * FROM tasks WHERE project=? AND id=?",(project,task)).fetchone()
        if not r: raise PolicyError("Task must belong to project")
        return r
    def create_project(self, name, goal, manager_provider="ChatGPT"):
        if manager_provider not in CAPABILITIES or "manage" not in CAPABILITIES[manager_provider]:
            raise PolicyError("Incompatible simulated manager")
        project, manager = uid(), uid()
        with self.tx():
            self.db.execute("INSERT INTO projects(id,name,goal,manager) VALUES(?,?,?,?)",(project,name,goal,manager))
            self._hire(project,manager,manager_provider,"General manager",manager_provider,None,None)
            self.event(project,"project.created",name=name,manager=manager,simulation=True)
        return project, manager
    def _hire(self, project, ident, name, role, provider, manager, capabilities):
        if provider not in CAPABILITIES: raise PolicyError("Unknown provider")
        caps = set(CAPABILITIES[provider] if capabilities is None else capabilities)
        if not caps or not caps <= CAPABILITIES[provider]: raise PolicyError("Capability not allowed for provider")
        if manager:
            depth=1; parent=self.employee(project,manager)
            while parent["manager"]:
                depth+=1; parent=self.employee(project,parent["manager"])
            if depth > 3: raise PolicyError("Maximum reporting depth is 3")
            if "manage" not in json.loads(self.employee(project,manager)["capabilities"]):
                raise PolicyError("Reporting manager has no management permission")
        self.db.execute("INSERT INTO employees VALUES(?,?,?,?,?,?,?,?)",
                        (ident,project,name,provider,role,GROUPS[provider],manager,make_json(sorted(caps))))
        self.event(project,"employee.hired",employee=ident,provider=provider,role=role,simulation=True)
    def hire(self, project, name, provider, role, manager=None, capabilities=None):
        with self.tx():
            p=self.project(project)
            if self.db.execute("SELECT count(*) FROM employees WHERE project=?",(project,)).fetchone()[0]>=25:
                raise PolicyError("Prototype workforce limit is 25")
            ident=uid()
            self._hire(project,ident,name,role,provider,manager or p["manager"],capabilities)
            return ident
    def set_quota(self, group, remaining):
        """Owner-entered simulated capacity; NULL means unknown and blocks dispatch."""
        if group not in set(GROUPS.values()) or (remaining is not None and (type(remaining) is not int or remaining<0)):
            raise PolicyError("Invalid simulated quota")
        with self.tx():
            self._record_quota(group, remaining, "simulated_owner_input")

    def _record_quota(self, group, remaining, source):
        self.db.execute(
            """INSERT INTO quotas VALUES(?,?,?,?)
               ON CONFLICT(group_id) DO UPDATE SET remaining=excluded.remaining,
               source=excluded.source,observed=excluded.observed""",
            (group, remaining, source, time.time()),
        )
        projects = self.db.execute(
            "SELECT DISTINCT project FROM employees WHERE group_id=? ORDER BY project", (group,)
        )
        for row in projects:
            self.event(row["project"], "quota.changed", group=group, remaining=remaining, simulation=True)
    def add_task(self, project, title, capability, preferred, dependencies=(), fallbacks=(), criteria="Owner reviews result"):
        with self.tx():
            self.project(project)
            if len(set(dependencies))!=len(dependencies): raise PolicyError("Duplicate dependency")
            if len(set(fallbacks))!=len(fallbacks) or preferred in fallbacks: raise PolicyError("Duplicate fallback")
            for d in dependencies: self.task(project,d)
            for e in (preferred,*fallbacks):
                emp=self.employee(project,e)
                if capability not in json.loads(emp["capabilities"]): raise PolicyError("Employee capability mismatch")
            # Dependencies can refer only to existing tasks; immutable graph means no cycles.
            task=uid()
            self.db.execute("INSERT INTO tasks(id,project,title,capability,preferred,fallbacks,dependencies,criteria,state) VALUES(?,?,?,?,?,?,?,?,?)",
                            (task,project,title,capability,preferred,make_json(list(fallbacks)),make_json(list(dependencies)),criteria,"queued"))
            self.event(project,"task.queued",task,preferred=preferred,fallbacks=list(fallbacks))
            return task
    def pause(self, project, flag=True):
        with self.tx():
            self.project(project)
            self.db.execute("UPDATE projects SET paused=? WHERE id=?",(int(flag),project))
            self.event(project,"project.paused" if flag else "project.resumed")
    def emergency_stop(self, project):
        with self.tx():
            self.project(project)
            self.db.execute("UPDATE projects SET paused=1 WHERE id=?",(project,))
            for t in list(self.db.execute("SELECT * FROM tasks WHERE project=? AND state='running'",(project,))):
                self._checkpoint(t,"emergency stop")
            self.event(project,"project.emergency_stop")
    def _checkpoint(self,t,reason,partial=None):
        checkpoint=make_json({"attempt":t["attempt"],"assignee":t["assignee"],"reason":reason,
                              "partial_result":partial if partial is not None else t["result"],"title":t["title"]})
        self.db.execute("UPDATE tasks SET state='checkpointed',attempt=NULL,lease_until=NULL,checkpoint=?,reason=? WHERE id=?",
                        (checkpoint,reason,t["id"]))
        self.event(t["project"],"task.checkpointed",t["id"],reason=reason)
    def recover_expired(self, project, now=None):
        with self.tx():
            self.project(project)
            for t in list(self.db.execute("SELECT * FROM tasks WHERE project=? AND state='running' AND lease_until<=?",(project,time.time() if now is None else now))):
                self._checkpoint(t,"expired lease")
    def dispatch(self, project, *, lease_seconds=60):
        if not 1<=lease_seconds<=3600: raise PolicyError("Invalid lease")
        with self.tx():
            if self.project(project)["paused"]: return None
            running=self.db.execute("SELECT count(*) FROM tasks WHERE state='running'").fetchone()[0]
            if running>=4: return None
            for t in list(self.db.execute("SELECT * FROM tasks WHERE project=? AND state IN ('queued','checkpointed','awaiting_approval','blocked') ORDER BY rowid",(project,))):
                if t["attempts"]>=3:
                    self.db.execute("UPDATE tasks SET state='failed',reason='Attempt limit reached' WHERE id=?",(t["id"],))
                    self.event(project,"task.failed",t["id"],reason="Attempt limit reached")
                    continue
                deps=[self.task(project,d)["state"] for d in json.loads(t["dependencies"])]
                if any(x in {"failed","cancelled"} for x in deps):
                    if t["state"]!="blocked":
                        self.db.execute("UPDATE tasks SET state='blocked',reason='prerequisite failed' WHERE id=?",(t["id"],))
                        self.event(project,"task.blocked",t["id"],reason="prerequisite failed")
                    continue
                if any(x!="completed" for x in deps): continue
                # Only explicit owner-approved fallback IDs. One active task per employee.
                eligible=[]
                for ident in [t["preferred"],*json.loads(t["fallbacks"])]:
                    e=self.employee(project,ident)
                    if t["capability"] not in json.loads(e["capabilities"]): continue
                    q=self.db.execute("SELECT remaining FROM quotas WHERE group_id=?",(e["group_id"],)).fetchone()
                    if not q or q["remaining"] is None or q["remaining"]<=0: continue
                    if self.db.execute("SELECT 1 FROM tasks WHERE assignee=? AND state='running'",(ident,)).fetchone(): continue
                    eligible.append(e)
                if not eligible:
                    if t["state"]!="awaiting_approval":
                        self.db.execute("UPDATE tasks SET state='awaiting_approval',reason='No eligible preapproved employee' WHERE id=?",(t["id"],))
                        self.event(project,"approval.requested",t["id"],reason="No eligible preapproved employee")
                    continue
                emp=eligible[0]; attempt=uid()
                # Each simulated dispatch consumes one unit; no guessing or refunds.
                group = emp["group_id"]
                remaining = self.db.execute("SELECT remaining FROM quotas WHERE group_id=?", (group,)).fetchone()[0]
                self._record_quota(group, remaining - 1, "simulated_dispatch")
                self.db.execute("UPDATE tasks SET state='running',assignee=?,attempt=?,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?",
                                (emp["id"],attempt,time.time()+lease_seconds,t["id"]))
                if emp["id"]!=t["preferred"]:
                    self.event(project,"task.handoff",t["id"],employee=emp["id"],previous=t["assignee"] or t["preferred"])
                self.event(project,"task.started",t["id"],employee=emp["id"],attempt=attempt,simulation=True)
                return {"project":project,"task":t["id"],"attempt":attempt,"employee":emp["id"],
                        "provider":emp["provider"],"capability":t["capability"],"title":t["title"],"criteria":t["criteria"],
                        "checkpoint":t["checkpoint"],"simulation":True}
            return None
    def apply_result(self, project, task, attempt, result, outcome="completed"):
        if outcome not in {"completed","quota_exhausted","failed"}: raise PolicyError("Invalid outcome")
        if not isinstance(result,str) or len(result)>20000: raise PolicyError("Result must be bounded text")
        with self.tx():
            t=self.task(project,task)
            if t["state"]!="running" or t["attempt"]!=attempt or t["lease_until"]<=time.time():
                raise PolicyError("Stale or expired attempt")
            if outcome=="quota_exhausted":
                e=self.employee(project,t["assignee"])
                self._record_quota(e["group_id"], 0, "simulated_exhaustion")
                self.db.execute("UPDATE tasks SET result=? WHERE id=?",(result,task))
                self._checkpoint(t,"quota exhausted",result)
                self.event(project,"quota.exhausted",task,group=e["group_id"])
            else:
                state="reviewing" if outcome=="completed" else "failed"
                self.db.execute("UPDATE tasks SET state=?,result=?,attempt=NULL,lease_until=NULL WHERE id=?",(state,result,task))
                self.event(project,"task."+state,task,simulation=True)
    def accept(self, project, task):
        with self.tx():
            t=self.task(project,task)
            if t["state"]!="reviewing": raise PolicyError("Task is not awaiting review")
            self.db.execute("UPDATE tasks SET state='completed' WHERE id=?",(task,))
            self.event(project,"task.completed",task,review="owner accepted simulated result")
    def approve_fallback(self, project, task, employee):
        with self.tx():
            t=self.task(project,task)
            e=self.employee(project,employee)
            if t["state"] not in {"queued","checkpointed","awaiting_approval"}: raise PolicyError("Task not eligible for fallback")
            if t["capability"] not in json.loads(e["capabilities"]): raise PolicyError("Capability mismatch")
            fs=json.loads(t["fallbacks"])
            if employee not in fs and employee!=t["preferred"]: fs.append(employee)
            self.db.execute("UPDATE tasks SET fallbacks=? WHERE id=?",(make_json(fs),task))
            self.event(project,"approval.granted",task,employee=employee)
    def cancel(self,project,task):
        with self.tx():
            t=self.task(project,task)
            if t["state"] in TERMINAL: raise PolicyError("Task already terminal")
            self.db.execute("UPDATE tasks SET state='cancelled',attempt=NULL,lease_until=NULL WHERE id=?",(task,))
            self.event(project,"task.cancelled",task)
    def event_cursor(self, project):
        return self.db.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM events WHERE project=?", (project,)
        ).fetchone()[0]

    def has_event_cursor(self, project, after):
        return after == 0 or self.db.execute(
            "SELECT 1 FROM events WHERE project=? AND seq=?", (project, after)
        ).fetchone() is not None

    def events_after(self, project, after, *, limit=100):
        return self.db.execute(
            "SELECT * FROM events WHERE project=? AND seq>? ORDER BY seq LIMIT ?",
            (project, after, limit),
        ).fetchall()

    def snapshot(self,project, *, include_events=True):
        p=dict(self.project(project))
        def rows(sql,params): return [dict(r) for r in self.db.execute(sql,params)]
        snapshot = {"simulation":True,"project":p,"employees":rows("SELECT * FROM employees WHERE project=?",(project,)),
                "tasks":rows("SELECT * FROM tasks WHERE project=? ORDER BY rowid",(project,)),
                "quotas":rows("SELECT * FROM quotas WHERE group_id IN (SELECT group_id FROM employees WHERE project=?)",(project,))}
        if include_events:
            snapshot["events"] = rows("SELECT * FROM events WHERE project=? ORDER BY seq", (project,))
        return snapshot
