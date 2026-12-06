#!/usr/bin/env python3
"""Compare our filled package with results/reference/ (mock backend, data/).

The reference files were produced on the original data/sessions.json
(40 tasks, 320 requests); summary_dependency_fine_mock.json covers session_00
only. The reference coarse run used the starter coarse code, whose room:{id}
dependency tokens never occur in a graph diff, so its entries are never
invalidated; it is reproduced here with plain deps ∩ diff intersection
("coarse-starter") next to our room-level projection.

    python tools/check_reference.py --out results/reference_check.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_base import TrajectoryEnv  # noqa: E402
from agent_loop import Agent  # noqa: E402
from cache_strategies import build_strategy  # noqa: E402
from cache_strategies.base import CacheStrategy  # noqa: E402
from cache_strategies.dependency import DependencyStrategy  # noqa: E402
from llm.mock import MockLLMClient  # noqa: E402
from metrics import compute_metrics  # noqa: E402


class StarterCoarse(DependencyStrategy):
    """Plain intersection without room projection (= the shipped behaviour)."""

    def on_step(self, diff, step):
        CacheStrategy.on_step(self, diff, step)
        for key, entry in list(self.store.items()):
            if entry.deps & diff.changed:
                self.invalidate(key, step, task_id="")


def run(cache, granularity, sessions=None):
    llm = MockLLMClient()
    env = TrajectoryEnv(ROOT / "data")
    agent = Agent(env, llm, cache, prompts_dir=ROOT / "prompts", oracle="gold", granularity=granularity)
    events, offset = [], 0
    for sidx in (sessions if sessions is not None else range(len(env.sessions))):
        cache.store.clear()
        agent.run_session(sidx)
        events.extend(cache.events[offset:])
        offset = len(cache.events)
    return compute_metrics(events, llm.stats())


def fmt(m):
    return f"{m['llm_calls']} / {m['reuse_events']} / {m['stale_reuse']} / {m['stale_reuse_rate']:.1%}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    args = p.parse_args()
    ref_dir = ROOT / "results" / "reference"
    ref = lambda name: json.loads((ref_dir / f"summary_{name}_mock.json").read_text())  # noqa: E731
    rows = [
        ("none", run(build_strategy("none"), "fine"), ref("none_fine")),
        ("fixed k=3", run(build_strategy("fixed", k=3), "fine"), ref("fixed_k3_fine")),
        ("fixed k=5", run(build_strategy("fixed", k=5), "fine"), ref("fixed_k5_fine")),
        ("dependency fine, session_00", run(build_strategy("dependency", granularity="fine"), "fine", [0]),
         ref("dependency_fine")),
        ("dependency coarse-starter", run(StarterCoarse(granularity="coarse"), "coarse"), ref("dependency_coarse")),
        ("dependency fine (all 40 tasks)", run(build_strategy("dependency", granularity="fine"), "fine"), None),
        ("dependency coarse (room-level, ours)", run(build_strategy("dependency", granularity="coarse"), "coarse"), None),
    ]
    lines = ["# Reference check (mock, data/ = 40 tasks)", "",
             "calls / reuse / stale reuse / stale rate", "",
             "| config | ours | reference | match |", "|---|---|---|---|"]
    for name, ours, r in rows:
        match = "-" if r is None else ("yes" if (ours["llm_calls"], ours["reuse_events"], ours["stale_reuse"]) ==
                                       (r["llm_calls"], r["reuse_events"], r["stale_reuse"]) else "no")
        lines.append(f"| {name} | {fmt(ours)} | {fmt(r) if r else '-'} | {match} |")
    lines += ["", "summary_dependency_fine_mock.json covers session_00 only (64 requests). "
              "coarse-starter = shipped coarse code (room:{id} tokens never meet a diff, so nothing is invalidated)."]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
