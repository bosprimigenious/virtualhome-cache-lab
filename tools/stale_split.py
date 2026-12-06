#!/usr/bin/env python3
"""Split stale reuse of a real-model run into its two causes.

A reuse is judged against the gold answer of the current step, so a stale
reuse can come from
  - state_stale : the state changed since the entry was computed and the
                  strategy did not invalidate (a missed invalidation), or
  - model_error : the state-relevant gold did not change, but the cached model
                  answer was already wrong when it was computed.
The mock run of the same configuration caches the gold answer itself, so its
REUSE validity says exactly whether gold changed. Decisions are identical in
both runs (checked event by event), so the traces are zipped.

    python tools/stale_split.py --real results/qwen25-7b-60/all --mock results/mock60/all
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ORDER = ["none_fine", "fixed-k3_fine", "fixed-k5_fine", "fixed-k10_fine", "dependency_fine", "dependency_coarse"]


def load(path: Path):
    return [json.loads(line) for line in path.open(encoding="utf-8")]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--real", required=True)
    p.add_argument("--mock", required=True)
    p.add_argument("--out")
    args = p.parse_args()
    rows = {}
    for label in ORDER:
        real = load(Path(args.real) / f"trace_{label}_openai.jsonl")
        mock = load(Path(args.mock) / f"trace_{label}_mock.jsonl")
        assert [(e["step"], e["event"], e["key"]) for e in real] == \
               [(e["step"], e["event"], e["key"]) for e in mock], label
        r = {"reuse": 0, "valid": 0, "state_stale": 0, "model_error": 0}
        for re_, me in zip(real, mock):
            if re_["event"] != "REUSE":
                continue
            r["reuse"] += 1
            if re_["valid"]:
                r["valid"] += 1
            elif me["valid"] is False:
                r["state_stale"] += 1
            else:
                r["model_error"] += 1
        rows[label] = r
    text = json.dumps(rows, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(f"{'config':<20}{'reuse':>7}{'valid':>7}{'state_stale':>13}{'model_error':>13}")
    for label, r in rows.items():
        print(f"{label:<20}{r['reuse']:>7}{r['valid']:>7}{r['state_stale']:>13}{r['model_error']:>13}")


if __name__ == "__main__":
    main()
