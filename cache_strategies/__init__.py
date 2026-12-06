from cache_strategies.always_recompute import AlwaysRecomputeStrategy
from cache_strategies.fixed_expiry import FixedExpiryStrategy
from cache_strategies.dependency import DependencyStrategy

STRATEGIES = {
    "none": AlwaysRecomputeStrategy,
    "fixed": FixedExpiryStrategy,
    "dependency": DependencyStrategy,
}


def build_strategy(name: str, **kwargs) -> object:
    cls = STRATEGIES[name]
    return cls(**kwargs)
