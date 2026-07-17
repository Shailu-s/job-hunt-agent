# Job ranking model benchmark — 2026-07-17

The benchmark used the 15 committed coverage cases. Six deterministic hard
exclusions made no model call; each model ranked the same nine qualified jobs.
The run used the Responses API and low reasoning for GPT-5.6.

| Model | Exact priority | Eligible recall | Hard-exclusion precision | Input/output tokens | Latency | Estimated API cost |
|---|---:|---:|---:|---:|---:|---:|
| `gpt-4o-mini` | 86.67% | 100% | 100% | 1,331 / 91 | 16.91s | $0.00025 |
| `gpt-5.6-luna` | 60.00% | 100% | 100% | 1,322 / 90 | 10.55s | $0.00186 |
| `gpt-5.6-terra` | 60.00% | 100% | 100% | 1,322 / 160 | 10.74s | $0.00571 |

Cost estimates use the official per-million token rates available on the run
date: GPT-4o mini $0.15 input/$0.60 output, Luna $1/$6, and Terra $2.50/$15.

## Decision

Retain `gpt-4o-mini` as the production ranking default. It is the smallest and
least expensive candidate and had the best calibrated priority output on this
task. Keep the benchmark harness so a future model or prompt can be promoted
only after it beats this fixed baseline.

GPT-5.6 over-promoted strong-but-not-exceptional jobs to P1 with the current
prompt. This is a calibration mismatch, not a recall failure.
