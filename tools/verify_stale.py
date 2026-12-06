#!/usr/bin/env python3
"""Independent check of the stale-reuse split, without the mock run.

For every REUSE in a real-model trace: find the COMPUTE that produced the
cached value, take the model's raw reply for that call from llm_log.jsonl,
and compare
  (a) gold at the reuse step  vs  gold at the compute step  -> did the state change?
  (b) model reply             vs  gold at the compute step  -> was the answer already wrong?
using the package's judge.

    python tools/verify_stale.py results/qwen25-7b-60 dependency_fine
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent_base import TrajectoryEnv  # noqa: E402
from judge import equivalent, parse_json_loose  # noqa: E402

run, label = Path(sys.argv[1]), sys.argv[2]
env = TrajectoryEnv(ROOT / "data60")
golds = []  # (session, step, gold) in replay order
for s in range(len(env.sessions)):
    env.start_session(s)
    while env.next_task() is not None:
        while True:
            action, _, _, _, gold = env.step()
            if action is None:
                break
            golds.append((s, env.global_step, gold))

trace = [json.loads(l) for l in (run / "all" / f"trace_{label}_openai.jsonl").open(encoding="utf-8")]
log = [json.loads(l) for l in (run / label / "llm_log.jsonl").open(encoding="utf-8")]


def part(gold, key):
    return gold.get("location", {}).get(key[1], {}) if key[0] == "location" else gold.get("summary_slots", {})


ptr, n_call, sess, prev_step = 0, 0, 0, 0
cache = {}  # key -> (reply, gold_at_compute)
c = Counter()
for e in trace:
    if e["step"] < prev_step:  # new session: cache cleared
        cache.clear()
    prev_step = e["step"]
    while golds[ptr][1] != e["step"]:
        ptr += 1
    gold = golds[ptr][2]
    key = tuple(e["key"])
    if e["event"] == "COMPUTE":
        rec = log[n_call]
        n_call += 1
        assert rec["cache_type"] == key[0] and (key[0] == "summary" or rec["object"] == key[1]), (e, rec)
        cache[key] = (parse_json_loose(rec["reply"]), part(gold, key))
    elif e["event"] == "INVALIDATE":
        cache.pop(key, None)
    elif e["event"] == "REUSE":
        reply, g0 = cache[key]
        state_changed = not equivalent(g0, part(gold, key))
        wrong_at_compute = not equivalent(reply, g0)
        valid_now = equivalent(reply, part(gold, key))
        assert valid_now == e["valid"], e  # same verdict as the package's evaluation
        c[("reuse", key[0])] += 1
        c[("state_changed" if state_changed else "state_same", "wrong_at_compute" if wrong_at_compute else "right_at_compute",
           "stale" if not valid_now else "valid")] += 1
assert n_call == len(log)
for k, v in sorted(c.items(), key=str):
    print(k, v)
