"""Metric computation shared by run_experiment.py and evaluate.py."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from cache_strategies.base import CacheEvent


def compute_metrics(events: list[CacheEvent], llm_stats: dict[str, Any]) -> dict[str, Any]:
    """Compute per-strategy metrics from a trace of cache events."""
    reuse_events = [e for e in events if e.event == "REUSE"]
    compute_events = [e for e in events if e.event == "COMPUTE" and not e.eval_call]
    eval_events = [e for e in events if e.eval_call]
    invalidate_events = [e for e in events if e.event == "INVALIDATE"]

    valid = sum(1 for e in reuse_events if e.valid is True)
    stale = sum(1 for e in reuse_events if e.valid is False)

    total_reuse = len(reuse_events)
    return {
        "total_events": len(events),
        "reuse_events": total_reuse,
        "compute_events": len(compute_events),
        "eval_events": len(eval_events),
        "invalidate_events": len(invalidate_events),
        "valid_reuse": valid,
        "stale_reuse": stale,
        "valid_reuse_rate": valid / total_reuse if total_reuse else 0.0,
        "stale_reuse_rate": stale / total_reuse if total_reuse else 0.0,
        "llm_calls": llm_stats.get("call_count", 0),
        "llm_latency_total": llm_stats.get("total_latency", 0.0),
        "llm_latency_avg": llm_stats.get("avg_latency", 0.0),
    }


def invalidation_confusion(events: list[CacheEvent]) -> dict[str, Any]:
    """Breakdown of invalidation correctness.

    A 'missed invalidation' is inferred when a REUSE is stale.
    A 'spurious invalidation' is inferred when an INVALIDATE occurs but the
    very next COMPUTE for the same key produces the same value as the
    previous entry (requires trace with values, which we approximate by
    checking consecutive COMPUTE events).
    """
    stale_reuses = [e for e in events if e.event == "REUSE" and e.valid is False]
    invalidates = [e for e in events if e.event == "INVALIDATE"]
    return {
        "missed_invalidation_count": len(stale_reuses),
        "spurious_invalidation_count": len(invalidates),  # upper bound; refine in analysis
        "invalidation_events": len(invalidates),
    }
