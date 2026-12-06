"""Semantic equivalence judge for cached vs. recomputed answers.

【学生任务】equivalent() 中的归一化与字段比较规则由你补全。（已完成）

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
    "living room": "livingroom",
    "living_room": "livingroom",
    "bed room": "bedroom",
    "bath room": "bathroom",
    "coffee table": "coffeetable",
    "counter top": "countertop",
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
    """把值归一化为可比较的规范形式。

    至少考虑：大小写、首尾空白、冠词（the/a/an）、复数结尾、同义词表 _ALIAS。
    None 应归一化为一个稳定的占位符（如 "null"）。
    """
    if v is None:
        return "null"
    if not isinstance(v, str):
        v = json.dumps(v, sort_keys=True)
    s = v.casefold().strip()
    # node ids as printed in the prompt's graph text: "cabinet(7)" == "cabinet"
    s = re.sub(r"\s*\(\s*\d+\s*\)", "", s)
    for phrase, canon in _ALIAS.items():  # multi-word aliases inside a phrase
        if " " in phrase or "_" in phrase:
            s = re.sub(r"\b" + re.escape(phrase) + r"\b", canon, s)
    # punctuation only separates words ("CLOSED, OFF" == "CLOSED OFF")
    words = re.sub(r"[,;/|.:!?()\[\]\"']", " ", s).split()
    words = [w for w in words if w not in _ARTICLES]
    if not words or words in (["null"], ["none"]):
        return "null"
    words = [_ALIAS.get(_singular(w), _singular(w)) for w in words]
    s = _ALIAS.get(" ".join(words), " ".join(words))
    # word order carries no meaning in a state/location slot
    return " ".join(sorted(s.split()))


# articles, the connective "and", and IDLE (the generator's placeholder for an
# object without states, data/gen_trajectories.py) carry no information
_ARTICLES = {"the", "a", "an", "and", "idle"}


def _singular(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and w[:-2].endswith(("ch", "sh", "x", "z")):
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def equivalent(answer: dict[str, Any], reference: dict[str, Any]) -> bool:
    """判定两条结构化结果是否语义等价（键并集逐字段比较归一化结果）。

    提示：对两个字典的键集合并集逐字段比较 normalize_value 的结果；
    两个空字典视为等价，一空一非空视为不等价。
    """
    if not answer and not reference:
        return True
    if not answer or not reference:
        return False
    return all(normalize_value(answer.get(key)) == normalize_value(reference.get(key))
               for key in set(answer) | set(reference))
