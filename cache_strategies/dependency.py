"""Dependency-based invalidation cache.

【学生任务】补全 on_step 中的失效判定逻辑。
"""
from __future__ import annotations

from state_graph import Diff
from cache_strategies.base import CacheStrategy


class DependencyStrategy(CacheStrategy):
    name = "dependency"

    def __init__(self, granularity: str = "fine"):
        super().__init__()
        self.granularity = granularity

    def on_step(self, diff: Diff, step: int) -> None:
        """Called after each environment step with the graph diff.

        TODO（学生实现）：遍历缓存（self.store），判断哪些条目已经失效。

        提示：
          - diff.changed 是本步新增/删除的规范化 token 集合
          - 每个缓存条目 entry.deps 是生成该条目时记录的依赖集合
          - 两个集合满足什么关系时，该条目应当失效？
          - 失效时调用 self.invalidate(key, step, task_id="") 记录事件
        """
        raise NotImplementedError(
            "TODO: 实现基于依赖集合与 diff 交集的缓存失效判定")
