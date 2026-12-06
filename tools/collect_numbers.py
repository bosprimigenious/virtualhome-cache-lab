#!/usr/bin/env python3
"""Collect every number used in the report into one JSON file.

Sources (all produced by the package's own run_experiment.py / evaluate.py,
or by the tools in this folder):
  results/mock60/all, results/qwen25-7b-60/all, results/qwen36-35b-a3b-60/all
  results/audit60/*.json, results/*/stale_split.json, results/*/answer_errors_none.json
  results/promptcheck/s0-v3 (prompt check), data/ and data60/ (dataset statistics),
  results/reference/ (package reference, via tools/check_reference.py)

    python tools/collect_numbers.py --out results/numbers.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

LABELS = ["none_fine", "fixed-k3_fine", "fixed-k5_fine", "fixed-k10_fine", "dependency_fine", "dependency_coarse"]
AUDIT = {"fixed-k3_fine": "fixed-k3", "fixed-k5_fine": "fixed-k5", "fixed-k10_fine": "fixed-k10",
         "dependency_fine": "dependency-fine", "dependency_coarse": "dependency-coarse"}
RUNS = {"mock": ("mock60", "mock"), "qwen7b": ("qwen25-7b-60", "openai"), "qwen35b": ("qwen36-35b-a3b-60", "openai")}


def jload(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def by_kind(trace: Path) -> dict:
    out = {k: Counter() for k in ("location", "summary")}
    for line in trace.open(encoding="utf-8"):
        e = json.loads(line)
        kind = e["key"][0]
        if e["event"] == "COMPUTE":
            out[kind]["calls"] += 1
            out[kind]["latency"] += e["latency"]
        elif e["event"] == "REUSE":
            out[kind]["reuse"] += 1
            out[kind]["stale"] += e["valid"] is False
        elif e["event"] == "INVALIDATE":
            out[kind]["invalidations"] += 1
    return {k: dict(v) for k, v in out.items()}


def dataset(data_dir: Path) -> dict:
    sessions = jload(data_dir / "sessions.json")
    tasks = {p.stem: jload(p) for p in (data_dir / "tasks").glob("task_*.json")}
    used = [t for s in sessions for t in s["task_ids"]]
    steps = sum(len(tasks[t]["steps"]) for t in used)
    requests = sum(len(tasks[t]["steps"]) * (len(tasks[t]["target_objects"]) + 1) for t in used)

    def canon(g):
        return (sorted(json.dumps(n, sort_keys=True) for n in g["nodes"]),
                sorted(json.dumps(e, sort_keys=True) for e in g["edges"]))
    jumps = [[a, b] for s in sessions for a, b in zip(s["task_ids"], s["task_ids"][1:])
             if canon(tasks[a]["steps"][-1]["graph"]) != canon(tasks[b]["initial_graph"])]
    g0 = tasks[used[0]]["initial_graph"]
    classes = Counter(n["class_name"] for n in g0["nodes"])
    actions = Counter(st["action"].split()[0] for t in used for st in tasks[t]["steps"])
    return {"task_files": len(tasks), "sessions": len(sessions), "tasks_used": len(used),
            "tasks_per_session": [len(s["task_ids"]) for s in sessions], "steps": steps,
            "requests": requests, "within_session_discontinuities": jumps,
            "nodes": len(g0["nodes"]), "edges": len(g0["edges"]),
            "rooms": [n["class_name"] for n in g0["nodes"] if n.get("category") == "Rooms"],
            "duplicate_classes": {k: v for k, v in classes.items() if v > 1},
            "actions": dict(actions.most_common())}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    args = p.parse_args()
    res = ROOT / "results"
    out = {"data60": dataset(ROOT / "data60"), "data40": dataset(ROOT / "data")}

    for name, (folder, backend) in RUNS.items():
        allp = res / folder / "all"
        run = {}
        for label in LABELS:
            s = jload(allp / f"summary_{label}_{backend}.json")
            run[label] = {k: s[k] for k in ("llm_calls", "reuse_events", "valid_reuse", "stale_reuse",
                                            "valid_reuse_rate", "stale_reuse_rate", "invalidate_events",
                                            "llm_latency_total", "llm_latency_avg")}
            run[label]["by_kind"] = by_kind(allp / f"trace_{label}_{backend}.jsonl")
        out[name] = run
        if backend == "openai":
            out[name + "_manifest"] = {k: v for k, v in jload(res / folder / "manifest.json").items() if k != "runs"}
            out[name + "_stale_split"] = jload(res / folder / "stale_split.json")
            ae = jload(res / folder / "answer_errors_none.json")
            out[name + "_answer_accuracy"] = {k: ae[k] for k in ("accuracy", "overall", "wrong_fields", "examples")}
            out[name + "_error_types"] = {l: jload(res / folder / f"error_types_{l}.json")
                                          for l in ("none_fine", "dependency_fine")}

    out["audit"] = {label: jload(res / "audit60" / f"{AUDIT[label]}.json") for label in AUDIT}
    out["audit_fine_with_states"] = jload(res / "audit60" / "dependency-fine-with-states.json")

    pc = res / "promptcheck" / "s0-v3"
    out["promptcheck_s0"] = {"model": json.loads((pc / "llm_log.jsonl").open(encoding="utf-8").readline())["model"],
                             "calls": jload(pc / "summary_none_fine_openai.json")["llm_calls"]}

    import check_reference as cr
    from cache_strategies import build_strategy
    ref = lambda n: jload(ROOT / "results" / "reference" / f"summary_{n}_mock.json")  # noqa: E731
    keep = ("llm_calls", "reuse_events", "stale_reuse", "stale_reuse_rate")
    pick = lambda m: {k: m[k] for k in keep}  # noqa: E731
    out["reference_check"] = {
        "none": [pick(cr.run(build_strategy("none"), "fine")), pick(ref("none_fine"))],
        "fixed-k3": [pick(cr.run(build_strategy("fixed", k=3), "fine")), pick(ref("fixed_k3_fine"))],
        "fixed-k5": [pick(cr.run(build_strategy("fixed", k=5), "fine")), pick(ref("fixed_k5_fine"))],
        "coarse-starter": [pick(cr.run(cr.StarterCoarse(granularity="coarse"), "coarse")), pick(ref("dependency_coarse"))],
        "fine-session0": [pick(cr.run(build_strategy("dependency", granularity="fine"), "fine", [0])),
                          pick(ref("dependency_fine"))],
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", args.out)
    for name in RUNS:
        print(name, [(l, out[name][l]["llm_calls"], out[name][l]["stale_reuse"]) for l in LABELS])
    print("data60", {k: out["data60"][k] for k in ("tasks_used", "steps", "requests", "within_session_discontinuities")})


if __name__ == "__main__":
    main()
