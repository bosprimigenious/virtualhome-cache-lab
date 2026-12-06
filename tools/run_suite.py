#!/usr/bin/env python3
"""Run every strategy with the lab package's own run_experiment.py.

run_experiment.py names its outputs trace_{strategy}_{granularity}_{backend},
so fixed k=3/5/10 would overwrite each other in one directory. Each
configuration therefore runs in its own directory; the traces are then copied
into <out-root>/all/ under distinct names (trace_fixed-k3_fine_openai.jsonl
...) and the package's evaluate.py builds the comparison table from there.

Mock:
    python tools/run_suite.py --backend mock --data-dir data60 --out-root results/mock60
Real model (OpenAI-compatible HTTP endpoint):
    python tools/run_suite.py --backend openai --data-dir data60 --out-root results/qwen60 \
        --base-url http://HOST:PORT/v1 --model Qwen2.5-7B-Instruct --api-key KEY

For the openai backend each run goes through tools/logged_run.py, which only
adds a JSONL log of every raw model reply (needed for the error analysis) and
otherwise calls run_experiment.main() unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONFIGS = [
    ("none", ["--strategy", "none"]),
    ("fixed-k3", ["--strategy", "fixed", "--k", "3"]),
    ("fixed-k5", ["--strategy", "fixed", "--k", "5"]),
    ("fixed-k10", ["--strategy", "fixed", "--k", "10"]),
    ("dependency", ["--strategy", "dependency", "--granularity", "fine"]),
    ("dependency", ["--strategy", "dependency", "--granularity", "coarse"]),
]


def label_of(name: str, args: list[str]) -> str:
    gran = args[args.index("--granularity") + 1] if "--granularity" in args else "fine"
    return f"{name}_{gran}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--backend", choices=["mock", "openai"], required=True)
    p.add_argument("--data-dir", default="data60")
    p.add_argument("--out-root", required=True)
    p.add_argument("--base-url")
    p.add_argument("--model", default="Qwen2.5-7B-Instruct")
    p.add_argument("--api-key", default=os.environ.get("QWEN_API_KEY", "EMPTY"), help="default: $QWEN_API_KEY")
    p.add_argument("--extra-body", help='JSON passed to the provider, e.g. {"enable_thinking": false}')
    p.add_argument("--only", nargs="*", help="labels to run, e.g. none_fine dependency_fine")
    args = p.parse_args()

    out_root = (ROOT / args.out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    combined = out_root / "all"
    combined.mkdir(exist_ok=True)
    manifest = {"backend": args.backend, "data_dir": args.data_dir, "model": args.model,
                "base_url": args.base_url, "extra_body": args.extra_body,
                "temperature": 0.0, "max_tokens": 256, "oracle": "gold", "runs": []}

    for name, extra in CONFIGS:
        label = label_of(name, extra)
        if args.only and label not in args.only:
            continue
        run_dir = out_root / label
        if run_dir.exists():
            sys.exit(f"{run_dir} exists; refusing to overwrite a finished run")
        run_dir.mkdir()
        common = ["--backend", args.backend, "--oracle", "gold",
                  "--data-dir", str((ROOT / args.data_dir).resolve()), "--out-dir", str(run_dir)]
        if args.backend == "openai":
            if not args.base_url:
                sys.exit("--base-url is required for the openai backend")
            common += ["--base-url", args.base_url, "--model", args.model, "--api-key", args.api_key]
            cmd = [sys.executable, str(ROOT / "tools" / "logged_run.py"),
                   "--log", str(run_dir / "llm_log.jsonl")]
            if args.extra_body:
                cmd += ["--extra-body", args.extra_body]
            cmd += ["--"] + extra + common
        else:
            cmd = [sys.executable, str(ROOT / "run_experiment.py")] + extra + common
        shown = [c if i == 0 or cmd[i - 1] != "--api-key" else "***" for i, c in enumerate(cmd)]
        print(f"[suite] {label}: {' '.join(shown)}", flush=True)
        start = time.time()
        with (run_dir / "stdout.log").open("w", encoding="utf-8") as log:
            subprocess.run(cmd, cwd=ROOT, check=True, stdout=log, stderr=subprocess.STDOUT)
        wall = time.time() - start
        backend = args.backend
        for kind in ("trace", "summary"):
            ext = "jsonl" if kind == "trace" else "json"
            src = next(run_dir.glob(f"{kind}_*_{backend}.{ext}"))
            shutil.copy(src, combined / f"{kind}_{name}_{label.split('_')[1]}_{backend}.{ext}")
        summary = json.loads(next(run_dir.glob(f"summary_*_{backend}.json")).read_text())
        manifest["runs"].append({"label": label, "command": shown,
                                 "wall_seconds": round(wall, 1), "llm_calls": summary["llm_calls"]})
        print(f"[suite] {label}: llm_calls={summary['llm_calls']} stale_rate={summary['stale_reuse_rate']:.3f} "
              f"latency={summary['llm_latency_total']:.1f}s wall={wall:.0f}s", flush=True)

    (out_root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    subprocess.run([sys.executable, str(ROOT / "evaluate.py"), "--results-dir", str(combined),
                    "--out", str(combined / "comparison.md")], cwd=ROOT, check=True)
    print((combined / "comparison.md").read_text())


if __name__ == "__main__":
    main()
