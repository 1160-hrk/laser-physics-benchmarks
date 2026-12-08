# Offline HTML visualization

The existing report command now renders additional static SVG panels in standalone HTML. It reads saved JSON only; no calculations are repeated, no new dependencies or network requests, no JavaScript or external assets.

    uv run --locked laserbench report results/comparison.json --format html --output results/comparison.html
    uv run --locked laserbench report results/en02.json --format html --output results/en02.html

Open the HTML in a browser. The full existing table remains available. CSV and Markdown retain their tabular format.

- Single-job comparisons: per-profile case relative indices and complete-group indices, with a dashed reference line at 1000. No bar for absent, invalid, smoke or incompatible case indices. Incomplete group values remain unavailable.
- Parallel comparisons: matched throughput, within-machine speedup where a one-worker baseline exists, and parallel efficiency with a 100% ideal reference. The auto label shows reference/candidate resolved worker counts; auto compares whole-machine capacity, not equal workers.
- Raw parallel summaries: each recorded grouped batch window is displayed at its actual cumulative active-time interval rather than on an equally spaced category axis. These are interval averages, not instantaneous rates. Invalid/missing window values are omitted. Diagnostic windows can exist even for incomplete, failed, capped or resumed runs; consult the table and eligibility reasons.
- EN02 resource samples: direct-worker RSS sum and available system RAM in GiB. Missing samples and segment changes break the line. Use the recorded active-time coordinate, which excludes downtime and interbatch gaps. RSS can double-count shared pages and is not a peak process-tree measurement. Temperature and electrical power are not measured.

Panels are bounded to the first 120 rows or samples per chart, 20 grouped windows and 20 raw configurations; full tabular records remain available where already exposed by the report command, and the saved JSON remains authoritative for resource samples and other details. Chart values use the stored comparison and summary metrics. This does not independently verify the input file, authenticate a machine, or issue official scores. Use audit separately for recorded-data review. Reports retain escaped text; numerical SVG coordinates are generated from finite numeric values. No untrusted HTML or scripts are inserted.
