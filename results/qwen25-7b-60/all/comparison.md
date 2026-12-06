# Cache Strategy Comparison

| strategy | granularity | backend | reuse_events | valid_reuse | stale_reuse | valid_reuse_rate | stale_reuse_rate | llm_calls | llm_latency_total |
|---|---|---|---|---|---|---|---|---|---|
| dependency | coarse | openai | 332 | 131 | 201 | 0.39457831325301207 | 0.6054216867469879 | 148 | 616.711211300033 |
| dependency | fine | openai | 284 | 161 | 123 | 0.5669014084507042 | 0.43309859154929575 | 196 | 534.2142667000444 |
| fixed-k10 | fine | openai | 397 | 140 | 257 | 0.3526448362720403 | 0.6473551637279596 | 83 | 493.4626912001113 |
| fixed-k3 | fine | openai | 297 | 139 | 158 | 0.468013468013468 | 0.531986531986532 | 183 | 709.4090464000765 |
| fixed-k5 | fine | openai | 356 | 129 | 227 | 0.36235955056179775 | 0.6376404494382022 | 124 | 350.4246287999558 |
| none | fine | openai | 0 | 0 | 0 | 0.0 | 0.0 | 480 | 1698.727695199952 |

## Invalidation Analysis

| strategy | missed_invalidation | invalidation_events |
|---|---|---|
| dependency | 201 | 133 |
| dependency | 123 | 154 |
| fixed-k10 | 257 | 0 |
| fixed-k3 | 158 | 0 |
| fixed-k5 | 227 | 0 |
| none | 0 | 0 |
