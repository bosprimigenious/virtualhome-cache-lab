# Cache Strategy Comparison

| strategy | granularity | backend | reuse_events | valid_reuse | stale_reuse | valid_reuse_rate | stale_reuse_rate | llm_calls | llm_latency_total |
|---|---|---|---|---|---|---|---|---|---|
| dependency | coarse | openai | 332 | 212 | 120 | 0.6385542168674698 | 0.3614457831325301 | 148 | 127.2774827999383 |
| dependency | fine | openai | 284 | 279 | 5 | 0.9823943661971831 | 0.017605633802816902 | 196 | 152.40106889995513 |
| fixed-k10 | fine | openai | 397 | 196 | 201 | 0.49370277078085645 | 0.5062972292191436 | 83 | 64.96441160008544 |
| fixed-k3 | fine | openai | 297 | 207 | 90 | 0.696969696969697 | 0.30303030303030304 | 183 | 162.9863543000829 |
| fixed-k5 | fine | openai | 356 | 198 | 158 | 0.5561797752808989 | 0.4438202247191011 | 124 | 104.69036929999129 |
| none | fine | openai | 0 | 0 | 0 | 0.0 | 0.0 | 480 | 438.76253379991977 |

## Invalidation Analysis

| strategy | missed_invalidation | invalidation_events |
|---|---|---|
| dependency | 120 | 133 |
| dependency | 5 | 154 |
| fixed-k10 | 201 | 0 |
| fixed-k3 | 90 | 0 |
| fixed-k5 | 158 | 0 |
| none | 0 | 0 |
