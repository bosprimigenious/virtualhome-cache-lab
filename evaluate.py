#!/usr/bin/env python3
"""Standalone evaluator for VirtualHome cache-reuse results.

Reads results/trace_*.jsonl files and produces a comparison table.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from cache_strategies.base import CacheEvent
from metrics import compute_metrics, invalidation_confusion


def load_trace(path: Path) -> list[CacheEvent]:
    events = []
    with path.open() as f:
        for line in f:
            d = json.loads(line)
            events.append(CacheEvent(
                step=d["step"], task_id=d["task_id"], event=d["event"],
                key=tuple(d["key"]), valid=d["valid"], latency=d["latency"],
                eval_call=d["eval_call"],
            ))
    return events


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results-dir", default="results")
    p.add_argument("--out", default="results/comparison.md")
    args = p.parse_args()

    results_dir = Path(args.results_dir)
    traces = sorted(results_dir.glob("trace_*.jsonl"))
    if not traces:
        print("No trace files found.")
        return

    rows = []
    for trace in traces:
        # infer strategy/granularity/backend from filename
        stem = trace.stem  # trace_{strategy}_{granularity}_{backend}
        parts = stem.split("_")
        strategy = parts[1] if len(parts) > 1 else "unknown"
        granularity = parts[2] if len(parts) > 2 else ""
        backend = parts[3] if len(parts) > 3 else ""

        events = load_trace(trace)
        # reconstruct minimal llm stats from COMPUTE events
        compute_events = [e for e in events if e.event == "COMPUTE" and not e.eval_call]
        llm_stats = {
            "call_count": len(compute_events),
            "total_latency": sum(e.latency for e in compute_events),
            "avg_latency": (sum(e.latency for e in compute_events)
                            / max(len(compute_events), 1)),
        }
        m = compute_metrics(events, llm_stats)
        conf = invalidation_confusion(events)
        rows.append({
            "strategy": strategy,
            "granularity": granularity,
            "backend": backend,
            **m,
            **conf,
        })

    # write CSV
    csv_path = results_dir / "comparison.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # write Markdown
    md_path = Path(args.out)
    with md_path.open("w") as f:
        f.write("# Cache Strategy Comparison\n\n")
        headers = ["strategy", "granularity", "backend", "reuse_events",
                   "valid_reuse", "stale_reuse", "valid_reuse_rate",
                   "stale_reuse_rate", "llm_calls", "llm_latency_total"]
        f.write("| " + " | ".join(headers) + " |\n")
        f.write("|" + "|".join(["---"] * len(headers)) + "|\n")
        for r in rows:
            f.write("| " + " | ".join(str(r.get(h, "")) for h in headers) + " |\n")
        f.write("\n")
        f.write("## Invalidation Analysis\n\n")
        f.write("| strategy | missed_invalidation | invalidation_events |\n")
        f.write("|---|---|---|\n")
        for r in rows:
            f.write(f"| {r['strategy']} | {r['missed_invalidation_count']} "
                    f"| {r['invalidation_events']} |\n")

    print(f"Wrote {csv_path} and {md_path}")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
