"""Mock LLM client that derives answers from trajectory gold annotations.

Used for offline pipeline validation and unit tests. It parses the prompt to
identify the requested cache type and object, then returns the gold JSON
with a tiny fixed latency.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any


class MockLLMClient:
    """Deterministic mock backend.

    The prompt must contain a line of the form:
        CACHE_TYPE: location
        OBJECT: plate
    or
        CACHE_TYPE: summary

    The trajectory step gold data must be attached to the client via
    `set_gold(gold_dict)` before each call.
    """

    FIXED_LATENCY = 0.05

    def __init__(self):
        self._gold: dict[str, Any] = {}
        self.call_count = 0
        self.total_latency = 0.0

    def set_gold(self, gold: dict[str, Any]) -> None:
        self._gold = gold

    def chat(self, prompt: str, system: str | None = None) -> tuple[str, float]:
        start = time.perf_counter()
        cache_type = self._extract(r"CACHE_TYPE:\s*(\w+)", prompt)
        obj = self._extract(r"OBJECT:\s*(\w+)", prompt)

        if cache_type == "location" and obj:
            answer = self._gold.get("location", {}).get(obj, {})
            text = json.dumps(answer, ensure_ascii=False)
        elif cache_type == "summary":
            answer = self._gold.get("summary_slots", {})
            text = json.dumps(answer, ensure_ascii=False)
        else:
            text = "{}"

        # simulate a tiny bit of latency
        elapsed = max(time.perf_counter() - start, self.FIXED_LATENCY)
        self.call_count += 1
        self.total_latency += elapsed
        return text, elapsed

    def _extract(self, pattern: str, text: str) -> str | None:
        m = re.search(pattern, text, re.IGNORECASE)
        return m.group(1) if m else None

    def stats(self) -> dict[str, Any]:
        return {
            "call_count": self.call_count,
            "total_latency": self.total_latency,
            "avg_latency": self.total_latency / max(self.call_count, 1),
        }
