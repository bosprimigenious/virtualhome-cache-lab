# Reference check (mock, data/ = 40 tasks)

calls / reuse / stale reuse / stale rate

| config | ours | reference | match |
|---|---|---|---|
| none | 320 / 0 / 0 / 0.0% | 320 / 0 / 0 / 0.0% | yes |
| fixed k=3 | 124 / 196 / 61 / 31.1% | 124 / 196 / 61 / 31.1% | yes |
| fixed k=5 | 84 / 236 / 106 / 44.9% | 84 / 236 / 106 / 44.9% | yes |
| dependency fine, session_00 | 28 / 36 / 0 / 0.0% | 48 / 16 / 0 / 0.0% | no |
| dependency coarse-starter | 30 / 290 / 206 / 71.0% | 30 / 290 / 206 / 71.0% | yes |
| dependency fine (all 40 tasks) | 133 / 187 / 0 / 0.0% | - | - |
| dependency coarse (room-level, ours) | 99 / 221 / 82 / 37.1% | - | - |

summary_dependency_fine_mock.json covers session_00 only (64 requests). coarse-starter = shipped coarse code (room:{id} tokens never meet a diff, so nothing is invalidated).
