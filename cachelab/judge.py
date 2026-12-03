"""Versioned deterministic structured judgement; never calls another model."""
from __future__ import annotations

import re
from typing import Any

from .core import equivalent

VERSION = "structured-v3-normalized-aliases"

_ALIASES: dict[str, str] = {
    "refrigerator": "fridge",
    "icebox": "fridge",
    "microwave oven": "microwave",
    "television": "tv",
    "telly": "tv",
    "couch": "sofa",
    "coffee maker": "coffeemaker",
    "living room": "livingroom",
    "living_room": "livingroom",
    "bed room": "bedroom",
    "bed_room": "bedroom",
    "bath room": "bathroom",
    "bath_room": "bathroom",
    "cupboard": "cabinet",
    "counter top": "countertop",
}

_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+")


def _singularize(word: str) -> str:
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("es") and word[:-2].endswith(("ch", "sh", "x", "z")):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    return word


def normalize_term(value: Any) -> Any:
    """Normalize an object, container, or room name deterministically.

    Preserves None and non-string values as-is so missing keys and null values
    cannot be confused with strings.
    """
    if not isinstance(value, str):
        return value
    cleaned = " ".join(value.casefold().strip().split())
    cleaned = _ARTICLE_RE.sub("", cleaned)
    cleaned = cleaned.rstrip(".,;:!?")
    cleaned = _ALIASES.get(cleaned, cleaned)
    if " " not in cleaned:
        singular = _singularize(cleaned)
        cleaned = _ALIASES.get(singular, singular)
    return cleaned


def normalize_location(answer: Any) -> Any:
    if not isinstance(answer, dict):
        return answer
    return {key: normalize_term(value) for key, value in answer.items()}


def normalize_summary(answer: Any) -> Any:
    if not isinstance(answer, dict):
        return answer
    normalized = {}
    for key, value in answer.items():
        if isinstance(value, str):
            cleaned = " ".join(value.casefold().split())
            states, separator, room = cleaned.rpartition(" in ")
            if separator:
                state_tokens = sorted(set(states.split()))
                norm_room = normalize_term(room)
                value = " ".join(state_tokens) + " in " + norm_room
            else:
                value = normalize_term(cleaned)
        normalized[key] = value
    return normalized


def correct(answer: Any, gold: Any, kind: str) -> bool:
    if not isinstance(answer, dict) or not isinstance(gold, dict):
        return False
    if kind == "summary":
        return equivalent(normalize_summary(answer), normalize_summary(gold))
    if kind == "location":
        return equivalent(normalize_location(answer), normalize_location(gold))
    return equivalent(answer, gold)
