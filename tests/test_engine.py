import tempfile
import unittest
from pathlib import Path
from forgehq.engine import Engine, PolicyError

class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite"
        self.e=Engine(self.path)
        self.p,self.m=self.e.create_project("Demo","Simulation only")
        self.g=self.e.hire(self.p,"Gemini","Gemini","Research")
        self.a=self.e.hire(self.p,"Antigravity","Antigravity","Code")
        self.c=self.e.hire(self.p,"Codex","Codex","Code")
        self.q=self.e.hire(self.p,"Qwen","Qwen","Assistant")
        for group in ("openai","google","local"):self.e.set_quota(group,5)
    def tearDown(self):self.e.close();self.tmp.cleanup()
    def test_dag_review_and_restart(self):
        a=self.e.add_task(self.p,"plan","plan",self.m)
        b=self.e.add_task(self.p,"code","code",self.a,[a])
        packet=self.e.dispatch(self.p)
        self.assertEqual(packet["task"],a)
        self.assertIsNone(self.e.dispatch(self.p))
        self.e.apply_result(self.p,a,packet["attempt"],"mock")
        self.assertIsNone(self.e.dispatch(self.p))
        self.e.accept(self.p,a)
        self.e.close();self.e=Engine(self.path)
        self.assertEqual(self.e.dispatch(self.p)["task"],b)
    def test_approved_failover_and_shared_quota(self):
        t=self.e.add_task(self.p,"code","code",self.a,fallbacks=[self.c])
        packet=self.e.dispatch(self.p)
        self.e.apply_result(self.p,t,packet["attempt"],"partial","quota_exhausted")
        second=self.e.dispatch(self.p)
        self.assertEqual(second["employee"],self.c)
        self.assertIn("quota exhausted",second["checkpoint"])
        self.assertIn("partial",second["checkpoint"])
        self.e.add_task(self.p,"research","research",self.g)
        self.assertIsNone(self.e.dispatch(self.p))
        with self.assertRaises(PolicyError):self.e.apply_result(self.p,t,packet["attempt"],"stale")
    def test_unknown_and_no_fallback(self):
        self.e.set_quota("google",None)
        t=self.e.add_task(self.p,"code","code",self.a)
        self.assertIsNone(self.e.dispatch(self.p))
        self.assertEqual(self.e.task(self.p,t)["state"],"awaiting_approval")
        self.e.approve_fallback(self.p,t,self.c)
        self.assertEqual(self.e.dispatch(self.p)["employee"],self.c)
    def test_qwen_cannot_code(self):
        with self.assertRaises(PolicyError):self.e.add_task(self.p,"code","code",self.q)
        with self.assertRaises(PolicyError):self.e.hire(self.p,"Bad Qwen","Qwen","Code",capabilities=["code"])
    def test_cross_project_denied(self):
        p,m=self.e.create_project("Other","Other")
        with self.assertRaises(PolicyError):self.e.add_task(p,"code","code",self.a)
        t=self.e.add_task(self.p,"plan","plan",self.m)
        with self.assertRaises(PolicyError):self.e.add_task(p,"plan","plan",m,[t])
    def test_expired_lease_and_emergency_stop(self):
        t=self.e.add_task(self.p,"code","code",self.a)
        packet=self.e.dispatch(self.p,lease_seconds=1)
        self.e.recover_expired(self.p,now=10**12)
        with self.assertRaises(PolicyError):self.e.apply_result(self.p,t,packet["attempt"],"stale")
        new=self.e.dispatch(self.p)
        self.assertNotEqual(packet["attempt"],new["attempt"])
        self.e.emergency_stop(self.p)
        self.assertIsNone(self.e.dispatch(self.p))
        self.assertEqual(self.e.task(self.p,t)["state"],"checkpointed")
    def test_attempt_limit(self):
        t=self.e.add_task(self.p,"code","code",self.a)
        for _ in range(3):
            packet=self.e.dispatch(self.p)
            self.assertIsNotNone(packet)
            self.e.recover_expired(self.p,now=10**12)
        self.assertIsNone(self.e.dispatch(self.p))
        self.assertEqual(self.e.task(self.p,t)["state"],"failed")
    def test_cancel_blocks_dependents(self):
        a=self.e.add_task(self.p,"plan","plan",self.m)
        b=self.e.add_task(self.p,"code","code",self.a,[a])
        self.e.cancel(self.p,a);self.assertIsNone(self.e.dispatch(self.p))
        self.assertEqual(self.e.task(self.p,b)["state"],"blocked")
    def test_same_quota_across_projects(self):
        p,m=self.e.create_project("Other","Other")
        gem=self.e.hire(p,"Gemini","Gemini","Research")
        self.e.set_quota("google",1)
        self.e.add_task(self.p,"Research","research",self.g)
        self.e.add_task(p,"Research","research",gem)
        self.assertIsNotNone(self.e.dispatch(self.p))
        self.assertIsNone(self.e.dispatch(p))

if __name__=="__main__": unittest.main()
