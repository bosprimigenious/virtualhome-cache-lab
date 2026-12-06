#!/usr/bin/env python3
"""Extra report figures: experiment pipeline and the two causes of stale reuse.

    python tools/make_figures_extra.py --numbers results/numbers.json --out results/figs_report
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["mathtext.fontset"] = "stix"  # italic variables (k) in labels

C_VALID, C_STATE, C_MODEL = "#4C9A7B", "#C8553D", "#E0A84A"
LABELS = [("fixed-k3_fine", "固定$k$=3"), ("fixed-k5_fine", "固定$k$=5"), ("fixed-k10_fine", "固定$k$=10"),
          ("dependency_fine", "依赖·细粒度"), ("dependency_coarse", "依赖·粗粒度")]


def style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def pipeline(out: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 3.6)
    ax.axis("off")
    boxes = {
        "env": (0.1, 1.9, "轨迹回放环境\nTrajectoryEnv\n(会话内状态延续)"),
        "diff": (2.15, 1.9, "状态差分\nprev.diff(curr)\n新增/删除 token"),
        "onstep": (4.2, 1.9, "失效判定 on_step\n依赖集合与变化有交集\n→ 删除条目"),
        "get": (6.25, 1.9, "get_or_compute\n命中则复用\n否则调用模型"),
        "llm": (8.3, 1.9, "Qwen2.5-7B\n位置描述 / 环境摘要\n(结构化 JSON)"),
        "deps": (6.25, 0.15, "依赖提取\nfine / coarse\n写入缓存条目"),
        "judge": (8.3, 0.15, "评测：与逐步gold\n做语义等价判定\n(仅复用时)"),
    }
    for key, (x, y, text) in boxes.items():
        color = "#DCE8F5" if key in ("onstep", "deps") else "#F1F1F1"
        ax.add_patch(FancyBboxPatch((x, y), 1.6, 1.25, boxstyle="round,pad=0.04", fc=color, ec="#555555", lw=1))
        ax.text(x + 0.8, y + 0.625, text, ha="center", va="center", fontsize=8.5)

    def arrow(a, b, text=None, dy=0.0):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=12, color="#555555", lw=1))
        if text:
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.12 + dy, text, ha="center", fontsize=7.5, color="#333333")

    mid = 1.9 + 0.625
    arrow((1.74, mid), (2.11, mid), "每步")
    arrow((3.79, mid), (4.16, mid))
    arrow((5.84, mid), (6.21, mid), "请求")
    arrow((7.89, mid), (8.26, mid), "未命中")
    arrow((7.05, 1.86), (7.05, 1.44))
    arrow((9.1, 1.86), (9.1, 1.44))
    fig.savefig(out / "fig_pipeline.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def stale_split(numbers: dict, out: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, (key, title) in zip(axes, [("qwen7b", "Qwen2.5-7B-Instruct（主实验）"),
                                       ("qwen35b", "qwen3.6-35b-a3b（对照）")]):
        split = numbers[key + "_stale_split"]
        xs = range(len(LABELS))
        valid = [split[l]["valid"] for l, _ in LABELS]
        state = [split[l]["state_stale"] for l, _ in LABELS]
        model = [split[l]["model_error"] for l, _ in LABELS]
        for l, _ in LABELS:
            assert split[l]["valid"] + split[l]["state_stale"] + split[l]["model_error"] == split[l]["reuse"]
        ax.bar(xs, valid, 0.6, color=C_VALID, label="有效复用")
        ax.bar(xs, state, 0.6, bottom=valid, color=C_STATE, label="状态已变仍复用（漏失效）")
        ax.bar(xs, model, 0.6, bottom=[a + b for a, b in zip(valid, state)], color=C_MODEL,
               label="复用了生成时即错误的答案")
        for x, a, b, c in zip(xs, valid, state, model):
            ax.text(x, a + b + c + 4, f"{a}/{b}/{c}", ha="center", fontsize=7.5)
        ax.set_xticks(list(xs))
        ax.set_xticklabels([n for _, n in LABELS], fontsize=8.5)
        ax.set_xlabel(title, fontsize=9)
        style(ax)
    axes[0].set_ylabel("复用次数")
    top = max(numbers[k + "_stale_split"][l]["reuse"] for k in ("qwen7b", "qwen35b") for l, _ in LABELS)
    axes[0].set_ylim(0, top * 1.1)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.06))
    fig.tight_layout()
    fig.savefig(out / "fig_stale_split.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--numbers", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    numbers = json.loads(Path(a.numbers).read_text(encoding="utf-8"))
    pipeline(out)
    stale_split(numbers, out)
    print("wrote", out / "fig_pipeline.png", out / "fig_stale_split.png")


if __name__ == "__main__":
    main()
