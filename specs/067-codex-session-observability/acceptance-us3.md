# User story 3 live acceptance evidence

On 2026-12-01 the private Langfuse project accepted both `price-total` profiles for run `067-2d9fe2ab7bd444f2a76ba29f9a2010aa`. Both ran Codex with the same preinstalled Linux/arm64 image, `sha256:d9bc2888f7df7ccb250c796fbb0dd2bbd620d095d1e54c0144583c6f2c3922c8` (`speckit-067-main-bfb401a:local`).

| Measurement | Baseline | Foundation |
| --- | ---: | ---: |
| Wall time | 30.202 s | 37.822 s |
| Harbor environment setup | 1.217 s | 1.133 s |
| Harbor agent setup | 0.285 s | 0.185 s |
| Harbor agent execution | 23.105 s | 30.791 s |
| Harbor verifier | 0.352 s | 0.353 s |
| Input tokens | 120,038 | 178,105 |
| Cached input tokens | 112,512 | 164,224 |
| Output tokens | 507 | 676 |
| Model response intervals | 7 | 9 |
| Tool intervals | 6 | 9 |
| Verifier score | 1 (passed) | 1 (passed) |

The run directory is `.speckit/runtime/implement/067/benchmark-runs/067-2d9fe2ab7bd444f2a76ba29f9a2010aa`. It contains `price-total-baseline-vs-foundation.html` and the original bundles at `baseline/price-total/result.json` and `foundation/price-total/result.json`. Their sibling `codex-timings.json` files contain the response token counts and tool intervals displayed in the comparison.

The live acceptance matched the prompt and final response on each `benchmark.task` observation and matched shell and MCP arguments and results to the retained rollout. Foundation’s `semble.search` interval was 1.518 seconds. The `harbor-benchmark` environment plus each `benchmark-profile:*` tag selected the expected profile. The delivery receipt prevented replay from adding rows. The two traces had 41 distinct observations and four score IDs, with one usage-bearing generation each. [Baseline trace](http://127.0.0.1:3000/project/codex-sessions/traces/00dc0eef3ee51ad43c039da479a30b3f) · [Foundation trace](http://127.0.0.1:3000/project/codex-sessions/traces/b1cd58180c80e842cd53f7b0e9f4fcf5)

Model durations are estimates between recorded Codex events and can include orchestration and tool time. Provider inference and internal thinking durations were unavailable. Response counts show where input and cache usage changed. They cannot attribute tokens to individual prompt sections.
