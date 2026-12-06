"""OpenAI-compatible LLM client for vLLM, Ollama, or OpenAI API."""
from __future__ import annotations

import time
from typing import Any

from openai import OpenAI


class LLMClient:
    """Thin wrapper around the OpenAI chat completions API.

    Parameters
    ----------
    base_url:
        e.g. "https://api.openai.com/v1", "http://localhost:11434/v1" (Ollama),
        or "http://localhost:8000/v1" (vLLM).
    api_key:
        API key. For local servers any non-empty string works.
    model:
        Model name, e.g. "qwen2.5:7b-instruct" or "Qwen2.5-7B-Instruct".
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434/v1",
        api_key: str = "ollama",
        model: str = "qwen2.5:7b-instruct",
        temperature: float = 0.0,
        max_tokens: int = 256,
        timeout: float = 120.0,
        max_retries: int = 3,
    ):
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self.call_count = 0
        self.total_latency = 0.0

    def chat(self, prompt: str, system: str | None = None) -> tuple[str, float]:
        """Return (response_text, latency_seconds)."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            start = time.perf_counter()
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
                latency = time.perf_counter() - start
                text = resp.choices[0].message.content or ""
                self.call_count += 1
                self.total_latency += latency
                return text, latency
            except Exception as e:  # noqa: BLE001
                last_err = e
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError(f"LLM request failed: {last_err}")

    def stats(self) -> dict[str, Any]:
        return {
            "call_count": self.call_count,
            "total_latency": self.total_latency,
            "avg_latency": self.total_latency / max(self.call_count, 1),
        }
