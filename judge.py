"""Semantic equivalence judge for cached vs. recomputed answers.

【学生任务】equivalent() 中的归一化与字段比较规则由你补全。

真实模型的输出存在措辞波动："the plates" / "a Plate" / "refrigerator" / "fridge"
可能指同一个东西。判定两条结果是否"语义等价"需要先做归一化，再逐字段比较。
"""
from __future__ import annotations

import json
import re
from typing import Any


# 同义词归一表（可按需扩充）
_ALIAS = {
    "refrigerator": "fridge",
    "icebox": "fridge",
    "microwave oven": "microwave",
    "couch": "sofa",
    "television": "tv",
    "telly": "tv",
}


def parse_json_loose(text: str) -> dict[str, Any]:
    """Extract the first JSON object from text, tolerating markdown fences."""
    text = text.strip()
    # strip markdown code fences
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # try to find first {...} block
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def normalize_value(v: Any) -> str:
    """TODO（学生实现）：把值归一化为可比较的规范形式。

    至少考虑：大小写、首尾空白、冠词（the/a/an）、复数结尾、同义词表 _ALIAS。
    None 应归一化为一个稳定的占位符（如 "null"）。
    """
    raise NotImplementedError("TODO: 实现值归一化")


def equivalent(answer: dict[str, Any], reference: dict[str, Any]) -> bool:
    """TODO（学生实现）：判定两条结构化结果是否语义等价。

    提示：对两个字典的键集合并集逐字段比较 normalize_value 的结果；
    两个空字典视为等价，一空一非空视为不等价。
    """
    raise NotImplementedError("TODO: 实现语义等价判定")
