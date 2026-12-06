#!/usr/bin/env python3
"""Model answer accuracy: compare every logged model reply with the gold answer.

A real-model run directory (from tools/run_suite.py / tools/logged_run.py)
holds llm_log.jsonl with one entry per decision call, in call order. The same
configuration is replayed with the mock backend, which returns the gold answer
of the step at each call; cache decisions depend only on the state graph, so
the two call sequences must line up one-to-one (checked: same count, same
cache type and object per call).

    python tools/answer_errors.py results/qwen25-7b-60/none_fine --strategy none --data-dir data60
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_base import TrajectoryEnv  # noqa: E402
from agent_loop import Agent  # noqa: E402
from cache_strategies import build_strategy  # noqa: E402
from judge import equivalent, normalize_value, parse_json_loose  # noqa: E402
from llm.mock import MockLLMClient  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("run_dir")
    p.add_argument("--strategy", choices=["none", "fixed", "dependency"], required=True)
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--granularity", default="fine")
    p.add_argument("--data-dir", default="data60")
    p.add_argument("--sessions", type=int, nargs="*")
    p.add_argument("--out")
    args = p.parse_args()

    log = [json.loads(line) for line in (Path(args.run_dir) / "llm_log.jsonl").open(encoding="utf-8")]
    llm = MockLLMClient()
    gold_calls = []
    original = llm.chat

    def chat(prompt, system=None):
        text, lat = original(prompt, system)
        gold_calls.append(json.loads(text))
        return text, lat

    llm.chat = chat
    kwargs = {"k": args.k} if args.strategy == "fixed" else (
        {"granularity": args.granularity} if args.strategy == "dependency" else {})
    cache = build_strategy(args.strategy, **kwargs)
    env = TrajectoryEnv(ROOT / args.data_dir)
    agent = Agent(env, llm, cache, prompts_dir=ROOT / "prompts", granularity=args.granularity)
    for sidx in (args.sessions if args.sessions is not None else range(len(env.sessions))):
        cache.store.clear()
        agent.run_session(sidx)
    if len(gold_calls) != len(log):
        sys.exit(f"call count mismatch: log {len(log)} vs replay {len(gold_calls)}")

    total, wrong = Counter(), Counter()
    fields, examples = Counter(), defaultdict(list)
    for entry, gold in zip(log, gold_calls):
        kind = entry["cache_type"]
        if kind == "location" and gold.get("object") not in (None, entry["object"]):
            sys.exit("call order mismatch")
        answer = parse_json_loose(entry["reply"])
        total[kind] += 1
        if not equivalent(answer, gold):
            wrong[kind] += 1
            for key in set(answer) | set(gold):
                if normalize_value(answer.get(key)) != normalize_value(gold.get(key)):
                    fields[(kind, key)] += 1
                    if len(examples[f"{kind}.{key}"]) < 4:
                        examples[f"{kind}.{key}"].append({"model": answer.get(key), "gold": gold.get(key)})
    report = {
        "run_dir": args.run_dir,
        "accuracy": {k: {"correct": total[k] - wrong[k], "total": total[k],
                         "rate": round((total[k] - wrong[k]) / total[k], 4) if total[k] else None}
                     for k in ("location", "summary")},
        "overall": {"correct": sum(total.values()) - sum(wrong.values()), "total": sum(total.values())},
        "wrong_fields": {f"{k}.{f}": n for (k, f), n in fields.most_common()},
        "examples": examples,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("accuracy", "overall", "wrong_fields")}, ensure_ascii=False))
    for key, ex in list(examples.items())[:8]:
        print(key, ex[:3])


if __name__ == "__main__":
    main()
