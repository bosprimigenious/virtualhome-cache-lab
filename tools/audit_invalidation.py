#!/usr/bin/env python3
"""Invalidation audit (指导书第 4 节：漏失效 / 误失效 的数量与典型案例).

Runs the unmodified Agent loop with the mock backend, so every cached value is
the gold answer at the step it was computed. Each cache decision is then
compared with the gold answer at the current step:

  REUSE      + gold unchanged since the entry was computed -> correct retention
  REUSE      + gold changed                                -> missed invalidation
  INVALIDATE + gold changed                                -> correct invalidation
  INVALIDATE + gold unchanged                              -> false invalidation

Cache decisions of fixed/dependency strategies depend only on the state graph
and step counter, never on the model's text, so the same decisions are taken
with a real model (checked by tools/compare_decisions.py).

Usage:
    python tools/audit_invalidation.py --strategy dependency --granularity fine \
        --data-dir data --out results/audit_dependency_fine.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_base import TrajectoryEnv  # noqa: E402
from agent_loop import Agent  # noqa: E402
from cache_strategies import build_strategy  # noqa: E402
from judge import equivalent, parse_json_loose  # noqa: E402
from llm.mock import MockLLMClient  # noqa: E402


def gold_for(key: tuple, gold: dict) -> dict:
    if key[0] == "location":
        return gold.get("location", {}).get(key[1], {})
    return gold.get("summary_slots", {})


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--strategy", choices=["none", "fixed", "dependency"], required=True)
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--granularity", choices=["fine", "coarse"], default="fine")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--examples", type=int, default=5)
    p.add_argument("--out", required=True)
    p.add_argument("--variant", choices=["final", "with-states"], default="final",
                   help="with-states: ablation that also puts object state tokens into fine location deps")
    args = p.parse_args()
    if args.variant == "with-states":
        import dependency
        dependency._identity_tokens = dependency._node_tokens

    kwargs = {"k": args.k} if args.strategy == "fixed" else (
        {"granularity": args.granularity} if args.strategy == "dependency" else {})
    cache = build_strategy(args.strategy, **kwargs)
    llm = MockLLMClient()
    env = TrajectoryEnv(Path(args.data_dir))
    agent = Agent(env, llm, cache, prompts_dir=ROOT / "prompts", oracle="gold",
                  granularity=args.granularity)

    counts: Counter = Counter()
    examples: dict[str, list] = {"missed_invalidation": [], "false_invalidation": []}
    context = {"action": None}

    def changed_since(entry_value: str, key: tuple) -> bool:
        return not equivalent(parse_json_loose(entry_value), gold_for(key, llm._gold))

    def record(kind: str, key: tuple, entry, step: int) -> None:
        counts[(kind, key[0])] += 1
        if kind in examples and len(examples[kind]) < args.examples:
            examples[kind].append({
                "step": step, "task_id": env.task_id(), "action": context["action"],
                "key": list(key), "created_step": entry.created_step,
                "cached": parse_json_loose(entry.value), "gold_now": gold_for(key, llm._gold),
            })

    original_invalidate = cache.invalidate

    def audited_invalidate(key, step, task_id):
        entry = cache.store.get(key)
        if entry is not None:
            kind = "correct_invalidation" if changed_since(entry.value, key) else "false_invalidation"
            record(kind, key, entry, step)
        original_invalidate(key, step, task_id)

    cache.invalidate = audited_invalidate

    original_get = cache.get_or_compute

    def audited_get(key, compute, deps_fn, step, task_id):
        entry = cache.store.get(key)
        before = len(cache.events)
        result = original_get(key, compute, deps_fn, step, task_id)
        event = cache.events[before].event if len(cache.events) > before else None
        if entry is not None and event == "REUSE":
            kind = "missed_invalidation" if changed_since(entry.value, key) else "correct_retention"
            record(kind, key, entry, step)
        elif entry is not None and event == "COMPUTE" and args.strategy == "fixed":
            # expiry acts as the invalidation of a fixed-window cache
            kind = "correct_invalidation" if changed_since(entry.value, key) else "false_invalidation"
            record(kind, key, entry, step)
        return result

    cache.get_or_compute = audited_get

    original_step = env.step

    def step_with_action():
        out = original_step()
        context["action"] = out[0]
        return out

    env.step = step_with_action

    for sidx in range(len(env.sessions)):
        cache.store.clear()
        agent.run_session(sidx)

    kinds = ["correct_retention", "missed_invalidation", "correct_invalidation", "false_invalidation"]
    table = {kind: {"location": counts[(kind, "location")], "summary": counts[(kind, "summary")],
                    "total": counts[(kind, "location")] + counts[(kind, "summary")]} for kind in kinds}
    label = args.strategy + (f"_k{args.k}" if args.strategy == "fixed" else "") + f"_{args.granularity}"
    label += "" if args.variant == "final" else "_" + args.variant
    report = {"config": label, "data_dir": str(args.data_dir), "llm_calls": llm.call_count,
              "counts": table, "examples": examples}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(label, "calls", llm.call_count, {k: v["total"] for k, v in table.items()})


if __name__ == "__main__":
    main()
