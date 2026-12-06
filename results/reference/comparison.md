# Cache Strategy Comparison

| strategy | granularity | backend | reuse_events | valid_reuse | stale_reuse | valid_reuse_rate | stale_reuse_rate | llm_calls | llm_latency_total |
|---|---|---|---|---|---|---|---|---|---|
| dependency | coarse | mock | 290 | 84 | 206 | 0.2896551724137931 | 0.7103448275862069 | 30 | 1.5000000000000007 |
| dependency | fine | mock | 16 | 16 | 0 | 1.0 | 0.0 | 48 | 2.3999999999999995 |
| fixed | k3 | fine | 196 | 135 | 61 | 0.6887755102040817 | 0.3112244897959184 | 124 | 6.199999999999986 |
| fixed | k5 | fine | 236 | 130 | 106 | 0.5508474576271186 | 0.4491525423728814 | 84 | 4.199999999999993 |
| none | fine | mock | 0 | 0 | 0 | 0.0 | 0.0 | 320 | 16.000000000000092 |

## Invalidation Analysis

| strategy | missed_invalidation | invalidation_events |
|---|---|---|
| dependency | 206 | 0 |
| dependency | 0 | 45 |
| fixed | 61 | 0 |
| fixed | 106 | 0 |
| none | 0 | 0 |
