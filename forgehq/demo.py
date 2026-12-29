"""Run a real scheduler with entirely fake AI results, then inspect its durable state."""
import argparse
import json
from pathlib import Path
from .adapters import AdapterResult, AttemptRef, FakeAdapter, TaskRequest
from .engine import Engine

def run(path):
    e=Engine(path)
    try:
        p,m=e.create_project("ForgeHQ test office","Simulate a website delivery workflow")
        gem=e.hire(p,"Gemini analyst","Gemini","Research")
        ant=e.hire(p,"Antigravity engineer","Antigravity","Engineering")
        cod=e.hire(p,"Codex engineer","Codex","Engineering reserve")
        cla=e.hire(p,"Clawd reviewer","Claude","QA")
        qwen=e.hire(p,"Qwen assistant","Qwen","Documentation")
        for group,n in {"openai":5,"google":3,"anthropic":2,"local":4}.items(): e.set_quota(group,n)
        a=e.add_task(p,"Plan requirements","plan",m)
        b=e.add_task(p,"Research candidate architecture","research",gem,[a])
        c=e.add_task(p,"Implement sandbox feature","code",ant,[b],[cod])
        d=e.add_task(p,"Review feature","review",cla,[c])
        e.add_task(p,"Summarize completion","summarize",qwen,[d])
        adapters = {
            provider: FakeAdapter(provider)
            for provider in ("ChatGPT", "Gemini", "Codex", "Claude", "Qwen")
        }
        adapters["Antigravity"] = FakeAdapter(
            "Antigravity",
            {(p, c): AdapterResult("quota_exhausted", "Mock partial implementation checkpoint")},
        )
        for _ in range(10):
            packet=e.dispatch(p)
            if not packet: break
            print(f"[SIMULATION] {packet['provider']}: {packet['title']}")
            request = TaskRequest(
                ref=AttemptRef(packet["project"], packet["task"], packet["attempt"]),
                employee=packet["employee"],
                provider=packet["provider"],
                capability=packet["capability"],
                data_class="synthetic",
                title=packet["title"],
                criteria=packet["criteria"],
                checkpoint=packet["checkpoint"],
                simulation=packet["simulation"],
            )
            adapter = adapters[request.provider]
            ref = adapter.submit(request)
            result = adapter.poll(ref)
            e.apply_result(ref.project, ref.task, ref.attempt, result.text, result.outcome)
            if result.outcome == "quota_exhausted":
                print("  Mock shared Google quota exhausted; switching only to preapproved Codex.")
            if result.outcome == "completed":
                e.accept(ref.project, ref.task)
        snap=e.snapshot(p)
        print(json.dumps({"project":p,"tasks":[{"title":t["title"],"state":t["state"]} for t in snap["tasks"]],
                          "quotas":snap["quotas"],"database":str(path)},indent=2))
        return p
    finally: e.close()
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--db",type=Path,default=Path("forgehq_demo.sqlite3"))
    args=parser.parse_args()
    if args.db.exists(): parser.error("Choose a new database path to avoid changing previous demo state.")
    run(args.db)
