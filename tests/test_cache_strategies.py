# -*- coding: utf-8 -*-
"""Unit tests for the three cache strategies（验收标准）."""
from cache_strategies.always_recompute import AlwaysRecomputeStrategy
from cache_strategies.dependency import DependencyStrategy
from cache_strategies.fixed_expiry import FixedExpiryStrategy
from state_graph import Diff


def _compute(value="v"):
    return value, 0.01


def test_always_recompute_never_reuses():
    c = AlwaysRecomputeStrategy()
    v, reused, _ = c.get_or_compute(("location", "plate"), lambda: _compute(),
                                    lambda: frozenset(), step=1, task_id="t")
    assert not reused
    v, reused, _ = c.get_or_compute(("location", "plate"), lambda: _compute(),
                                    lambda: frozenset(), step=2, task_id="t")
    assert not reused


def test_fixed_expiry_window():
    c = FixedExpiryStrategy(k=3)
    c.get_or_compute(("summary",), lambda: _compute(), lambda: frozenset(),
                     step=1, task_id="t")
    _, reused, _ = c.get_or_compute(("summary",), lambda: _compute("new"),
                                    lambda: frozenset(), step=2, task_id="t")
    assert reused
    _, reused, _ = c.get_or_compute(("summary",), lambda: _compute("new"),
                                    lambda: frozenset(), step=3, task_id="t")
    assert reused
    # step - created_step >= k -> recompute
    _, reused, _ = c.get_or_compute(("summary",), lambda: _compute("new"),
                                    lambda: frozenset(), step=4, task_id="t")
    assert not reused


def test_dependency_invalidates_on_intersection():
    c = DependencyStrategy(granularity="fine")
    c.get_or_compute(("location", "plate"), lambda: _compute(),
                     lambda: frozenset({"edge:12:ON:11"}), step=1, task_id="t")
    # unrelated change: entry survives
    c.on_step(Diff(added=frozenset({"edge:99:IN:1"}), removed=frozenset()), 2)
    _, reused, _ = c.get_or_compute(("location", "plate"), lambda: _compute("x"),
                                    lambda: frozenset(), step=2, task_id="t")
    assert reused
    # touching change: entry invalidated
    c.on_step(Diff(added=frozenset(), removed=frozenset({"edge:12:ON:11"})), 3)
    _, reused, _ = c.get_or_compute(("location", "plate"), lambda: _compute("x"),
                                    lambda: frozenset(), step=3, task_id="t")
    assert not reused


def test_dependency_records_events():
    c = DependencyStrategy()
    c.get_or_compute(("summary",), lambda: _compute(), lambda: frozenset({"a"}),
                     step=1, task_id="t0")
    c.on_step(Diff(added=frozenset({"a"}), removed=frozenset()), 2)
    events = [(e.event, e.key) for e in c.events]
    assert ("COMPUTE", ("summary",)) in events
    assert ("INVALIDATE", ("summary",)) in events
