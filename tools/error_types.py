#!/usr/bin/env python3
"""Classify model-answer mismatches (vs gold at the same step) by error type.

  extra_container : summary slot has an extra 'ON <object>' phrase; removing it makes it equal to gold
  missing_state   : same room, model states are a strict subset of gold states
  wrong_state     : same room, other state differences (incl. invented states such as ON for a mug)
  wrong_room      : room differs (for book: often the other instance)
  location.*      : location fields (mostly an invented container where gold has none)

Per REUSE event (stale only) for a cache config, or per COMPUTE for none_fine.
    python tools/error_types.py results/qwen25-7b-60 dependency_fine [out.json]
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent_base import TrajectoryEnv  # noqa: E402
from judge import normalize_value, parse_json_loose  # noqa: E402

ROOMS = {"kitchen", "livingroom", "bedroom", "bathroom"}
run, label = Path(sys.argv[1]), sys.argv[2]
env = TrajectoryEnv(ROOT / "data60")
golds = {}
for s in range(len(env.sessions)):
    env.start_session(s)
    while env.next_task() is not None:
        while True:
            a, _, _, _, g = env.step()
            if a is None:
                break
            golds[env.global_step] = g
part = lambda g, k: g.get("location", {}).get(k[1], {}) if k[0] == "location" else g.get("summary_slots", {})  # noqa: E731


def slot_type(r, g):
    rw, gw = normalize_value(r).split(), normalize_value(g).split()
    # drop 'on <non-room object>' phrases
    raw = re.sub(r"\(\d+\)", "", str(r or "")).lower()
    stripped = re.sub(r"\bon\s+(?!in\b)([a-z_]+)(?=\s+in\b)", lambda m: "" if m.group(1) not in ROOMS else m.group(0), raw)
    if stripped != raw and normalize_value(stripped) == normalize_value(g):
        return "extra_container"
    rr, gr = set(rw) & ROOMS, set(gw) & ROOMS
    if rr != gr:
        return "wrong_room"
    rs, gs = set(rw) - ROOMS - {"in"}, set(gw) - ROOMS - {"in"}
    return "missing_state" if rs < gs else "wrong_state"


trace = [json.loads(l) for l in (run / "all" / f"trace_{label}_openai.jsonl").open(encoding="utf-8")]
log = [json.loads(l) for l in (run / label / "llm_log.jsonl").open(encoding="utf-8")]
n, cache = 0, {}
per_event, per_field = Counter(), Counter()
examples = {}
for e in trace:
    k = tuple(e["key"])
    if e["event"] == "COMPUTE":
        cache[k] = parse_json_loose(log[n]["reply"])
        n += 1
    check = (e["event"] == "REUSE" and e["valid"] is False) or (label == "none_fine" and e["event"] == "COMPUTE")
    if not check:
        continue
    r, g = cache[k], part(golds[e["step"]], k)
    types = set()
    for f in set(r) | set(g):
        if normalize_value(r.get(f)) != normalize_value(g.get(f)):
            t = f"location.{f}" if k[0] == "location" else slot_type(r.get(f), g.get(f))
            types.add(t)
            per_field[(k[0] if k[0] == "location" else f, t)] += 1
            examples.setdefault(t, {"field": f, "model": r.get(f), "gold": g.get(f)})
    if types:
        per_event[(k[0], "only_extra_container" if types == {"extra_container"} else "other")] += 1
print("events:", dict(per_event))
if len(sys.argv) > 3:
    out = {"config": label, "run": str(run),
           "events": {f"{k}.{t}": v for (k, t), v in per_event.items()},
           "examples": examples,
           "fields": [{"field": f, "type": t, "count": v} for (f, t), v in per_field.most_common()]}
    Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for kv in sorted(per_field.items(), key=lambda x: -x[1]):
    print(kv)
