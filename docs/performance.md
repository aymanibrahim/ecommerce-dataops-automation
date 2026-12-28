# Local pipeline benchmark

**28 December 2026 · Linux ARM64 · CPython 3.14.6 · uv 0.13.14**

The pipeline processed 21,400 synthetic rows across four files in a median of **11.59 seconds**. At 107,000 combined rows, the median rose to **58.39 seconds**, exceeding the 30-second ETL target in every trial at that size. The largest individual file contained 75,000 sales lines. These measurements do not demonstrate support for 100,000 rows or 25 MB **per file**, or a three-second dashboard response.

## Measured results

| Scale | Combined rows | Input bytes | Accepted | Rejected | Findings | Median (s) | Min–max (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1× | 2,140 | 258,140 | 2,006 | 134 | 142 | 1.367 | 1.348–1.398 |
| 10× | 21,400 | 2,577,800 | 20,060 | 1,340 | 1,420 | 11.588 | 11.397–11.655 |
| 50× | 107,000 | 12,887,400 | 100,300 | 6,700 | 7,100 | 58.391 | 57.798–58.839 |

All nine runs published with expected rejections. For every run, accepted plus rejected records equaled source records. Verified marketing revenue scaled with the distinct order namespaces. The [raw measurements](benchmark_results.json) include each run's time, counts, reconciliation totals and stored row counts.

### File sizes on disk

| File | 1× bytes | 10× bytes | 50× bytes | 50× rows |
|---|---:|---:|---:|---:|
| `sales.csv` | 199,712 | 1,995,797 | 9,978,397 | 75,000 |
| `customers.csv` | 20,851 | 207,952 | 1,039,512 | 20,000 |
| `products.csv` | 3,318 | 32,703 | 163,303 | 3,000 |
| `marketing.csv` | 34,259 | 341,348 | 1,706,188 | 9,000 |

## Reproduce

From the project root after [setup](setup_guide.md):

```bash
uv run --python 3.14.6 python scripts/benchmark_pipeline.py --scales 1 10 50 --repeats 3 > benchmark-local.json
```

Each run calls `run_pipeline` against a new temporary database, report directory and archive. Elapsed wall time includes local CSV reads, validation, cleaning, reconciliation, original-file archiving, SQLite writes and CSV publication. It excludes imports, test-data preparation, cleanup, dashboard rendering, automation delivery and network transfers. Trials share one process and may benefit from filesystem caching. The host was not reserved for the benchmark.

The harness repeats the corrupted fixture with distinct ID prefixes across files and claims. Even the 1× trial rewrites IDs, so file sizes differ from the bundled fixture. The dates and category names repeat; this does not reproduce the distribution of an unknown business. The benchmark does not measure memory limits, concurrent users, live connectors or production capacity.

## Before adapting to an SME

Use the [mapping example](source_mapping.md) to agree on order grain, date boundaries, currency and evidence availability. Ask for the normal and peak file sizes, field widths, order-line distribution and delivery deadline. Recreate those characteristics with synthetic fixtures and repeat on the intended machine. If the workload resembles the largest trial and must finish within 30 seconds, profile validation and database writes before committing to that deadline. Measure interactive dashboard response separately.
