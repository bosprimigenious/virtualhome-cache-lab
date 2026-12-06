"""Dependency-based invalidation cache.

【学生任务】补全 on_step 中的失效判定逻辑。（已完成）
"""
from __future__ import annotations

from state_graph import Diff
from cache_strategies.base import CacheStrategy


def room_level_changes(changed: frozenset[str]) -> frozenset[str]:
    """Project a token diff onto room level for the coarse granularity.

    Coarse dependency sets are written as ``room:{id}`` (see
    dependency.extract_location_deps). The graph diff only contains node/edge
    tokens, so it is mapped to the same vocabulary: an IN edge appearing or
    disappearing (``edge:x:IN:r``) means the membership of room ``r`` changed
    and yields ``room:r``. State flips and moves inside a room are invisible
    at this granularity by design.
    """
    rooms = set()
    for token in changed:
        parts = token.split(":")
        if len(parts) == 4 and parts[0] == "edge" and parts[2] == "IN":
            rooms.add(f"room:{parts[3]}")
    return frozenset(rooms)


class DependencyStrategy(CacheStrategy):
    name = "dependency"

    def __init__(self, granularity: str = "fine"):
        super().__init__()
        self.granularity = granularity

    def on_step(self, diff: Diff, step: int) -> None:
        """Called after each environment step with the graph diff.

        An entry is stale exactly when the changed tokens intersect its
        dependency set (deps ∩ changed ≠ ∅); such entries are removed and an
        INVALIDATE event is recorded. For the coarse granularity the diff is
        first projected onto room tokens.
        """
        changed = diff.changed
        if self.granularity == "coarse":
            changed = room_level_changes(changed)
        if not changed:
            return
        for key, entry in list(self.store.items()):
            if entry.deps & changed:
                self.invalidate(key, step, task_id="")
