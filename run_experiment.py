#!/usr/bin/env python3
"""Run the VirtualHome cache-reuse experiment.

Examples
--------
Mock backend (no GPU, no API key):
    python run_experiment.py --backend mock --strategy dependency --oracle gold

Ollama:
    python run_experiment.py --backend openai --base-url http://localhost:11434/v1 \
        --model qwen2.5:7b-instruct --strategy fixed --k 5

vLLM:
    python run_experiment.py --backend openai --base-url http://localhost:8000/v1 \
        --model Qwen2.5-7B-Instruct --strategy dependency --granularity coarse
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from agent_base import TrajectoryEnv
from agent_loop import Agent
from cache_strategies import build_strategy
from llm.client import LLMClient
from llm.mock import MockLLMClient
from metrics import compute_metrics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--strategy", choices=["none", "fixed", "dependency"],
                   default="dependency")
    p.add_argument("--k", type=int, default=5,
                   help="expiry window for fixed strategy")
    p.add_argument("--granularity", choices=["fine", "coarse"], default="fine")
    p.add_argument("--backend", choices=["openai", "mock"], default="mock")
    p.add_argument("--base-url", default="http://localhost:11434/v1")
    p.add_argument("--api-key", default="ollama")
    p.add_argument("--model", default="qwen2.5:7b-instruct")
    p.add_argument("--oracle", choices=["gold", "shadow"], default="gold")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--out-dir", default="results")
    p.add_argument("--sessions", type=int, nargs="*", default=None,
                   help="session indices to run (default: all)")
    args = p.parse_args()

    # build LLM
    if args.backend == "mock":
        llm = MockLLMClient()
    else:
        llm = LLMClient(base_url=args.base_url, api_key=args.api_key,
                        model=args.model)

    # build strategy
    strat_kwargs = {}
    if args.strategy == "fixed":
        strat_kwargs["k"] = args.k
    elif args.strategy == "dependency":
        strat_kwargs["granularity"] = args.granularity
    cache = build_strategy(args.strategy, **strat_kwargs)

    env = TrajectoryEnv(args.data_dir)
    agent = Agent(env, llm, cache, oracle=args.oracle,
                  granularity=args.granularity)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(exist_ok=True)

    all_events = []
    session_ids = args.sessions if args.sessions is not None else range(len(env.sessions))
    offset = 0
    for sidx in session_ids:
        print(f"[run] session {sidx}")
        # a new session is a fresh world instance: clear cached entries
        # (events keep accumulating for the trace)
        cache.store.clear()
        agent.run_session(sidx)
        # run_session returns the cumulative event list; take only new ones
        new_events = cache.events[offset:]
        offset = len(cache.events)
        all_events.extend(new_events)

    # write trace
    trace_path = out_dir / f"trace_{args.strategy}_{args.granularity}_{args.backend}.jsonl"
    with trace_path.open("w") as f:
        for e in all_events:
            f.write(json.dumps({
                "step": e.step,
                "task_id": e.task_id,
                "event": e.event,
                "key": list(e.key),
                "valid": e.valid,
                "latency": e.latency,
                "eval_call": e.eval_call,
            }, ensure_ascii=False) + "\n")

    # metrics
    summary = compute_metrics(all_events, llm.stats())
    summary.update({
        "strategy": args.strategy,
        "granularity": args.granularity,
        "backend": args.backend,
        "oracle": args.oracle,
        "k": args.k if args.strategy == "fixed" else None,
    })
    summary_path = out_dir / f"summary_{args.strategy}_{args.granularity}_{args.backend}.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))

    print(json.dumps(summary, indent=2))
    print(f"Wrote {trace_path} and {summary_path}")


if __name__ == "__main__":
    main()
