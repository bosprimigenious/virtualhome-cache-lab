# Cache Strategy Comparison

| strategy | granularity | backend | reuse_events | valid_reuse | stale_reuse | valid_reuse_rate | stale_reuse_rate | llm_calls | llm_latency_total |
|---|---|---|---|---|---|---|---|---|---|
| dependency | coarse | mock | 332 | 212 | 120 | 0.6385542168674698 | 0.3614457831325301 | 148 | 7.4 |
| dependency | fine | mock | 284 | 284 | 0 | 1.0 | 0.0 | 196 | 9.8 |
| fixed-k10 | fine | mock | 397 | 195 | 202 | 0.491183879093199 | 0.5088161209068011 | 83 | 4.15 |
| fixed-k3 | fine | mock | 297 | 207 | 90 | 0.696969696969697 | 0.30303030303030304 | 183 | 9.15 |
| fixed-k5 | fine | mock | 356 | 198 | 158 | 0.5561797752808989 | 0.4438202247191011 | 124 | 6.2 |
| none | fine | mock | 0 | 0 | 0 | 0.0 | 0.0 | 480 | 24.0 |

## Invalidation Analysis

| strategy | missed_invalidation | invalidation_events |
|---|---|---|
| dependency | 120 | 133 |
| dependency | 0 | 154 |
| fixed-k10 | 202 | 0 |
| fixed-k3 | 90 | 0 |
| fixed-k5 | 158 | 0 |
| none | 0 | 0 |
