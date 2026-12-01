# Performance Benchmarks — V1 Baseline

**Status:** Methodology complete. Baseline numbers **pending first run** on
reference hardware. Run the bench and paste the output table below.

**Report reference:** §15.4 performance acceptance criteria.

---

## Why this document exists

The Phase 6 report §15.4 requires the following targets to be "validated
through load testing before being advertised":

- Events processed per second
- Ingestion latency
- Detection latency
- Dashboard query latency
- Concurrent collectors
- Database resource usage

This document is the "measured, not advertised" record for those six metrics.
V1 makes **no performance claims** until the baseline table below is
populated by an actual run.

---

## How to run

```bash
cd backend

# First-time or schema-reset run:
python -m bench --events 100000 --alerts 1000 --reset

# Subsequent runs (uses existing schema):
python -m bench --events 100000 --alerts 1000
```

## Baseline results

| Benchmark             | Iter | p50 (ms) | p95 (ms) | p99 (ms) | Throughput     |
|-----------------------|------|----------|----------|----------|----------------|
| upload_single         | 3    | 1226.17  | 1338.51  | 1348.50  | 804.9 events/s |
| upload_single         | 3    | 1110.91  | 1173.53  | 1179.10  | 899.2 events/s |
| collector_batch       | 3    | 216.39   | 219.18   | 219.43   | 469.3 events/s |
| detection_worker      | 3    | 37298.11 | 83055.09 | 87122.37 | 18.7 events/s  |
| events_list           | 3    | 24.59    | 25.68    | 25.77    | —              |
| events_list_filter_ip | 3    | 24.84    | 25.00    | 25.02    | —              |
| alerts_list_filter    | 3    | 21.37    | 25.75    | 26.14    | —              |
| dashboard             | 3    | 59.73    | 62.09    | 62.30    | —              |
| concurrent_ingest     | 3    | 215.73   | 232.25   | 233.72   | 931.2 events/s |