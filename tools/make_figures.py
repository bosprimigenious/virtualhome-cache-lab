#!/usr/bin/env python
"""Draw report figures from existing experiment result files (no experiments run)."""
import argparse
import json
import sys
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["mathtext.fontset"] = "stix"  # italic variables (k) in labels
COMPACT = "--compact" in sys.argv  # column-width figures for the two-column report
ANN = 7 if COMPACT else 9


def FS(w, h):
    return (4.2, 3.0) if COMPACT else (w, h)


def ticks(ax, labels):
    if COMPACT:
        ax.set_xticklabels(labels, rotation=30, ha="right", rotation_mode="anchor")
    else:
        ax.set_xticklabels(labels)

# key, label, summary-file stem (strategy_granularity), audit file stem
CONFIGS = [
    ("none", "无缓存", "none_fine", None),
    ("k3", "固定$k$=3", "fixed-k3_fine", "fixed-k3"),
    ("k5", "固定$k$=5", "fixed-k5_fine", "fixed-k5"),
    ("k10", "固定$k$=10", "fixed-k10_fine", "fixed-k10"),
    ("dep_fine", "依赖·细粒度", "dependency_fine", "dependency-fine"),
    ("dep_coarse", "依赖·粗粒度", "dependency_coarse", "dependency-coarse"),
]
COLORS = {"none": "#9AA0A6", "k3": "#C9B38A", "k5": "#B59A6A", "k10": "#9C8352",
          "dep_fine": "#1F6FB2", "dep_coarse": "#8FB8DA"}
C_COMPUTE, C_VALID, C_STALE = "#9AA0A6", "#4C9A7B", "#C8553D"
C_MISS, C_FALSE = "#C8553D", "#E0A84A"


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=3)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(fig, out, name):
    fig.tight_layout()
    p = os.path.join(out, name)
    fig.savefig(p, dpi=200)
    plt.close(fig)
    print("wrote", p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--backend", choices=["mock", "openai"], required=True)
    ap.add_argument("--audit", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--compact", action="store_true", help="column-width figures")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    S = {k: load(os.path.join(a.results, f"summary_{stem}_{a.backend}.json"))
         for k, _, stem, _ in CONFIGS}
    labels = {k: l for k, l, _, _ in CONFIGS}
    keys = [c[0] for c in CONFIGS]
    xl = [labels[k] for k in keys]
    cols = [COLORS[k] for k in keys]

    # 1. calls + stale rate
    fig, ax = plt.subplots(figsize=FS(8, 4.5))
    calls = [S[k]["llm_calls"] for k in keys]
    bars = ax.bar(xl, calls, color=cols, width=0.6)
    for b, v in zip(bars, calls):
        ax.annotate(str(v), (b.get_x() + b.get_width() / 2, v), ha="center",
                    va="bottom", xytext=(0, 2), textcoords="offset points", fontsize=ANN)
    ax.set_xticks(range(len(xl)))
    ticks(ax, xl)
    ax.set_ylabel("模型调用次数")
    ax.set_ylim(0, max(calls) * 1.15)
    style(ax)
    ax2 = ax.twinx()
    # no reuse -> no stale reuse rate (the package reports 0.0 for an empty denominator)
    rate_idx = [i for i, k in enumerate(keys) if S[k]["reuse_events"] > 0]
    rates = [S[keys[i]]["stale_reuse_rate"] * 100 for i in rate_idx]
    ax2.plot([xl[i] for i in rate_idx], rates, "D", color=C_STALE, ms=8, linestyle="none")
    for i, r in zip(rate_idx, rates):
        ax2.annotate(f"{r:.1f}%", (i, r), ha="center", va="bottom",
                     xytext=(0, 7), textcoords="offset points", fontsize=ANN, color=C_STALE,
                     bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    ax2.set_ylabel("错误复用率(%)", color=C_STALE)
    ax2.set_ylim(0, max(max(rates) * 1.25, 1))
    ax2.spines["top"].set_visible(False)
    ax2.tick_params(axis="y", colors=C_STALE, length=3)
    save(fig, a.out, "fig_calls_stale.png")

    # 2. breakdown
    n_req = {S[k]["llm_calls"] + S[k]["reuse_events"] for k in keys}
    assert len(n_req) == 1, f"request totals differ across configs: {n_req}"
    total = n_req.pop()
    print("requests per config:", total)
    for k in keys:
        assert S[k]["valid_reuse"] + S[k]["stale_reuse"] == S[k]["reuse_events"], k
    fig, ax = plt.subplots(figsize=FS(8, 4.5))
    comp = [S[k]["llm_calls"] for k in keys]
    val = [S[k]["valid_reuse"] for k in keys]
    stl = [S[k]["stale_reuse"] for k in keys]
    ax.bar(xl, comp, color=C_COMPUTE, width=0.6, label="重新计算")
    ax.bar(xl, val, bottom=comp, color=C_VALID, width=0.6, label="有效复用")
    ax.bar(xl, stl, bottom=[c + v for c, v in zip(comp, val)], color=C_STALE,
           width=0.6, label="错误复用")
    for i in range(len(keys)):
        base = 0
        for v in (comp[i], val[i], stl[i]):
            if v > 0.04 * total:
                ax.text(i, base + v / 2, str(v), ha="center", va="center",
                        fontsize=ANN, color="white")
            base += v
    ax.set_xticks(range(len(xl)))
    ticks(ax, xl)
    ax.set_ylabel("请求数")
    ax.set_ylim(0, total * 1.15)
    ax.legend(frameon=False, ncol=3, loc="upper center")
    style(ax)
    save(fig, a.out, "fig_reuse_breakdown.png")

    # audit
    ak = [c for c in CONFIGS if c[3]]
    A = {c[0]: load(os.path.join(a.audit, c[3] + ".json"))["counts"] for c in ak}
    names = ["correct_retention", "missed_invalidation", "correct_invalidation", "false_invalidation"]
    print(f"{'config':<14}" + "".join(f"{n:>22}" for n in names))
    for k, l, _, _ in ak:
        print(f"{k:<14}" + "".join(f"{A[k][n]['total']:>22}" for n in names))

    # 3. invalidation
    import numpy as np
    fig, ax = plt.subplots(figsize=FS(8, 4.5))
    x = np.arange(len(ak))
    w = 0.36
    miss = [A[c[0]]["missed_invalidation"]["total"] for c in ak]
    fal = [A[c[0]]["false_invalidation"]["total"] for c in ak]
    b1 = ax.bar(x - w / 2, miss, w, color=C_MISS, label="漏失效")
    b2 = ax.bar(x + w / 2, fal, w, color=C_FALSE, label="误失效")
    for bs in (b1, b2):
        for b in bs:
            ax.annotate(str(int(b.get_height())), (b.get_x() + b.get_width() / 2, b.get_height()),
                        ha="center", va="bottom", xytext=(0, 2), textcoords="offset points", fontsize=ANN)
    ax.set_xticks(x)
    ticks(ax, [c[1] for c in ak])
    ax.set_ylabel("次数")
    ax.set_ylim(0, max(miss + fal + [1]) * 1.15)
    ax.legend(frameon=False)
    style(ax)
    save(fig, a.out, "fig_invalidation.png")

    # 4. granularity
    kinds = [("location", "位置描述"), ("summary", "环境摘要")]
    fig, axes = plt.subplots(1, 2, figsize=FS(8, 4.2), sharey=True)
    ymax = 1
    for ax, (ev, title) in zip(axes, [("missed_invalidation", "漏失效"), ("false_invalidation", "误失效")]):
        for j, (gk, gl) in enumerate([("dep_fine", "细粒度"), ("dep_coarse", "粗粒度")]):
            vals = [A[gk][ev][kd] for kd, _ in kinds]
            ymax = max(ymax, *vals)
            xs = np.arange(2) + (j - 0.5) * 0.36
            bs = ax.bar(xs, vals, 0.36, color=COLORS[gk], label=gl)
            for b, v in zip(bs, vals):
                ax.annotate(str(v), (b.get_x() + b.get_width() / 2, v), ha="center",
                            va="bottom", xytext=(0, 2), textcoords="offset points", fontsize=ANN)
        ax.set_xticks(range(2))
        ax.set_xticklabels([kl for _, kl in kinds])
        ax.set_xlabel(title)
        style(ax)
    axes[0].set_ylabel("次数")
    axes[0].set_ylim(0, ymax * 1.15)
    axes[1].legend(frameon=False)
    save(fig, a.out, "fig_granularity.png")

    # 5. latency
    if a.backend == "openai":
        fig, ax = plt.subplots(figsize=FS(8, 4.5))
        lat = [S[k]["llm_latency_total"] for k in keys]
        bars = ax.bar(xl, lat, color=cols, width=0.6)
        for b, v in zip(bars, lat):
            ax.annotate(f"{v:.1f}", (b.get_x() + b.get_width() / 2, v), ha="center",
                        va="bottom", xytext=(0, 2), textcoords="offset points", fontsize=ANN)
        ax.set_xticks(range(len(xl)))
        ticks(ax, xl)
        ax.set_ylabel("模型总延迟(秒)")
        ax.set_ylim(0, max(lat) * 1.15)
        style(ax)
        save(fig, a.out, "fig_latency.png")


if __name__ == "__main__":
    main()
