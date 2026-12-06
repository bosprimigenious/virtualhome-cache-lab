"""Fixed-step expiry cache.

【学生任务】补全 _should_reuse 的过期判定。
"""
from __future__ import annotations

from cache_strategies.base import CacheEntry, CacheStrategy


class FixedExpiryStrategy(CacheStrategy):
    name = "fixed_expiry"

    def __init__(self, k: int = 5):
        super().__init__()
        self.k = k

    def _should_reuse(self, entry: CacheEntry, step: int) -> bool:
        """TODO（学生实现）：条目在生成后 k 步内有效，超过即重新推理。

        提示：entry.created_step 记录了条目生成时的全局步数。
        """
        raise NotImplementedError("TODO: 实现固定步数过期判定")
