"""Base classes and data structures for cache strategies."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from state_graph import Diff


@dataclass
class CacheEntry:
    key: tuple          # e.g. ("location", "plate") or ("summary",)
    value: str          # LLM-generated text
    created_step: int   # global step counter when computed
    deps: frozenset[str]
    meta: dict[str, Any] = field(default_factory=dict)
    reuse_count: int = 0
    last_reused_step: int = -1


@dataclass
class CacheEvent:
    step: int
    task_id: str
    event: str          # COMPUTE / REUSE / INVALIDATE
    key: tuple
    valid: bool | None = None   # filled by evaluator when reusing
    latency: float = 0.0
    eval_call: bool = False     # True if this was a shadow evaluation call


class CacheStrategy:
    """Abstract cache strategy interface."""

    name = "base"

    def __init__(self):
        self.store: dict[tuple, CacheEntry] = {}
        self.events: list[CacheEvent] = []

    def on_step(self, diff: Diff, step: int) -> None:
        """Called after each environment step with the graph diff."""
        # default: no proactive invalidation

    def get_or_compute(
        self,
        key: tuple,
        compute: Callable[[], tuple[str, float]],
        deps_fn: Callable[[], frozenset[str]],
        step: int,
        task_id: str,
    ) -> tuple[str, bool, float]:
        """Return (value, was_reused, latency).

        Strategies decide whether to reuse; subclasses override _should_reuse.
        """
        entry = self.store.get(key)
        if entry is not None and self._should_reuse(entry, step):
            entry.reuse_count += 1
            entry.last_reused_step = step
            self.events.append(CacheEvent(step=step, task_id=task_id,
                                          event="REUSE", key=key))
            return entry.value, True, 0.0

        value, latency = compute()
        deps = deps_fn()
        self.store[key] = CacheEntry(key=key, value=value,
                                     created_step=step, deps=deps)
        self.events.append(CacheEvent(step=step, task_id=task_id,
                                      event="COMPUTE", key=key,
                                      latency=latency))
        return value, False, latency

    def _should_reuse(self, entry: CacheEntry, step: int) -> bool:
        return True

    def invalidate(self, key: tuple, step: int, task_id: str) -> None:
        if key in self.store:
            del self.store[key]
            self.events.append(CacheEvent(step=step, task_id=task_id,
                                          event="INVALIDATE", key=key))
