# -*- coding: utf-8 -*-
"""Unit tests for the semantic-equivalence judge（验收标准）."""
from judge import equivalent, normalize_value, parse_json_loose


def test_parse_plain_json():
    assert parse_json_loose('{"a": 1}') == {"a": 1}


def test_parse_json_in_markdown_fence():
    text = 'Here is the result:\n```json\n{"room": "kitchen"}\n```'
    assert parse_json_loose(text) == {"room": "kitchen"}


def test_parse_json_embedded_in_text():
    assert parse_json_loose('answer: {"x": "plate"} done') == {"x": "plate"}


def test_parse_garbage_returns_empty():
    assert parse_json_loose('no json here') == {}


def test_normalize_strips_articles_and_plurals():
    assert normalize_value("The plates") == "plate"
    assert normalize_value("a  Mug") == "mug"


def test_normalize_alias():
    assert normalize_value("refrigerator") == "fridge"
    assert normalize_value("couch") == "sofa"


def test_equivalent_basic():
    a = {"object": "plate", "container": "cabinet", "room": "kitchen"}
    b = {"object": "the plate", "container": "cabinet", "room": "Kitchen"}
    assert equivalent(a, b)


def test_equivalent_detects_difference():
    a = {"container": "cabinet"}
    b = {"container": "sink"}
    assert not equivalent(a, b)


def test_equivalent_empty():
    assert equivalent({}, {})
    assert not equivalent({}, {"a": 1})
