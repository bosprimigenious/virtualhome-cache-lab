"""Always recompute: no caching at all (baseline)."""
from __future__ import annotations

from cache_strategies.base import CacheStrategy


class AlwaysRecomputeStrategy(CacheStrategy):
    name = "always_recompute"

    def get_or_compute(self, key, compute, deps_fn, step, task_id):
        value, latency = compute()
        # still store deps so we can count "what would have been reused"
        deps = deps_fn()
        from cache_strategies.base import CacheEntry, CacheEvent
        self.store[key] = CacheEntry(key=key, value=value,
                                     created_step=step, deps=deps)
        self.events.append(CacheEvent(step=step, task_id=task_id,
                                      event="COMPUTE", key=key,
                                      latency=latency))
        return value, False, latency
