# Treasury Fiscal Data Toolkit

[![CI](https://github.com/ichbinhyeok/treasury-finance-dataset-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/ichbinhyeok/treasury-finance-dataset-pipeline/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Code license: MIT](https://img.shields.io/badge/code%20license-MIT-green.svg)](LICENSE)

A dependency-free Python toolkit for researchers and developers who need
reproducible exports from the [U.S. Treasury Fiscal Data API](https://fiscaldata.treasury.gov/api-documentation/).
Collect complete paginated results, preserve raw values and source metadata,
check data quality, and verify files offline. Includes a specialized Treasury
average-interest-rate pipeline and its original reproducible snapshot.

**Status:** alpha (0.1.0). No API key or third-party runtime packages required.
The toolkit is not affiliated with the Treasury.

## Install from source

```bash
git clone https://github.com/ichbinhyeok/treasury-finance-dataset-pipeline.git
cd treasury-finance-dataset-pipeline
python -m pip install .
treasury-data --help
```

PyPI publication is not yet announced; source installation is the supported
installation method for now. You can also use `python -m treasury_data` from
the checkout.

## Quick start

### Download and check the complete interest-rate dataset

```bash
treasury-data rates --output-dir ./rates-snapshot
treasury-data validate --output-dir ./rates-snapshot
```

The output directory must be new. This command normalizes the official source,
validates fiscal/calendar fields and composite keys, and writes seven files
including raw rows, a CSV/JSONL pair, a quality report and SHA-256 manifest.

### Fetch filtered Fiscal Data rows from the CLI

```bash
treasury-data fetch v2/accounting/od/avg_interest_rates \
  --sort record_date,security_type_desc,security_desc \
  --filter 'record_date:gte:2025-01-01' \
  --fields record_date,security_type_desc,security_desc,avg_interest_rate_amt \
  --key record_date --key security_type_desc --key security_desc \
  --output-dir ./filtered-rates
treasury-data verify --output-dir ./filtered-rates
```

The generic client accepts documented v1/v2 endpoint paths, sort, filter and
field arguments. It preserves source values instead of guessing numeric types.
For a different endpoint, use its documented fields and a stable sort; choose
a key that uniquely identifies a row. The quality report states whether key
uniqueness was checked.

### Python API

```python
from treasury_data import FiscalDataClient, export_dataset, verify_dataset

client = FiscalDataClient(page_size=500)
rows, metadata = client.collect(
    "v2/accounting/od/avg_interest_rates",
    sort="record_date,security_type_desc,security_desc",
    filter="record_date:gte:2025-01-01",
)
quality = export_dataset(
    "my-rates",
    rows,
    metadata,
    key_fields=("record_date", "security_type_desc", "security_desc"),
)
print(quality["status"], quality["row_count"])
print(verify_dataset("my-rates"))
```

Generic exports contain `data.csv`, `data.jsonl`, `quality_report.json`,
`collection_metadata.json`, and `manifest.json`. The JSONL preserves exact
JSON value types; CSV is intended for tabular analysis. Never open
untrusted CSV content directly in spreadsheet software without reviewing
potential formulas.

- [User guide and limitations](docs/USAGE.md)
- [Contribution guide](CONTRIBUTING.md)
- [Package release procedure](docs/RELEASING.md)
- [Scheduled refresh artifacts](https://github.com/ichbinhyeok/treasury-finance-dataset-pipeline/actions/workflows/refresh.yml)

## Data refresh

The refresh workflow is configured to rebuild and validate the complete
interest-rate dataset on Wednesdays (07:23 UTC) or by manual dispatch.
Successful runs upload a downloadable verified snapshot retained for 30 days.
The checked-in July 2026 sample stays pinned to its original collection; the
workflow does not rewrite the repository or create commits. Scheduled
workflows run on the default branch and GitHub may disable them in inactive
repositories, so check the linked Actions page before treating an artifact as
current.

## Original committed snapshot (July 2026)

| Metric | Result |
|---|---:|
| Source rows collected | 4,977 |
| Output rows | 4,977 |
| Date coverage | 2001-01-31 to 2026-06-30 |
| Unique-key duplicates | 0 |
| Primary-key nulls | 0 |
| Source interest-rate nulls | 28 |
| Quality status | `PASS_WITH_WARNINGS` |

The 28 blank rate values are present as literal `null` values in historical
source records. They are retained as blank measures and surfaced in
[`quality_report.json`](data/quality_report.json).

## Repository layout

```text
.
├── pyproject.toml
├── treasury_data/
├── collect_treasury_rates.py
├── validate_artifacts.py
├── data/
│   ├── collection_metadata.json
│   ├── manifest.json
│   ├── quality_report.json
│   ├── raw_treasury_average_interest_rates.jsonl
│   ├── schema.json
│   ├── treasury_average_interest_rates.csv
│   └── treasury_average_interest_rates.jsonl
├── tests/
│   ├── test_collect_treasury_rates.py
│   ├── test_fiscaldata_toolkit.py
│   └── test_validate_artifacts.py
├── .github/workflows/
├── docs/
├── DATA_SOURCE.md
├── LICENSE
└── README.md
```

## Reproduce the dataset

Python 3.10 or newer is sufficient. No API key or third-party package is
required.

```bash
python collect_treasury_rates.py --output-dir refreshed-data
```

Use a different page size to exercise pagination:

```bash
python collect_treasury_rates.py --output-dir refreshed-data --page-size 777
```

Run the offline unit tests:

```bash
python -m unittest discover -s tests -v
```

Validate every committed artifact without a network request:

```bash
python validate_artifacts.py --output-dir data
```

## What the pipeline checks

- Retries transient request failures with exponential backoff.
- Paginates against the API's declared total rather than assuming one response.
- Fails fast when required source fields disappear.
- Parses dates, percentages, and numeric calendar fields into stable types.
- Uses `record_date + security_type + security_description` as a composite key.
- Fails on empty datasets, blank keys, duplicate keys, invalid domain values,
  and inconsistent calendar or fiscal fields.
- Reports nulls, date coverage, suspicious percentage values, and API metadata.
- Writes the official API endpoint on every output row for durable provenance.
- Saves the raw API rows and verifies both normalized formats against them.
- Records SHA-256 hashes and byte sizes for six generated artifacts.
- Exits non-zero on a failed collection or validation.

The CI workflow is configured to compile and test the toolkit, install its
wheel on Python 3.10–3.13, validate all committed artifacts offline, and
perform a complete live-source collection on branch pushes.

## Data grain

One row represents one Treasury security description or aggregate category on
one reporting date. `average_interest_rate_percent` is expressed as a percent:
`3.409` means **3.409%**, not `0.03409`.

Example:

```csv
record_date,security_type,security_description,average_interest_rate_percent
2026-06-30,Marketable,Treasury Bills,3.706
2026-06-30,Marketable,Treasury Notes,3.283
2026-06-30,Marketable,Treasury Bonds,3.430
```

## Source and licensing

The data comes from the U.S. Department of the Treasury, Bureau of the Fiscal
Service:

- [Official dataset page](https://fiscaldata.treasury.gov/datasets/average-interest-rates-treasury-securities/)
- [Official API endpoint](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates)

The MIT license covers this repository's original code. It does not claim
ownership of U.S. Treasury data. See [DATA_SOURCE.md](DATA_SOURCE.md) for source
and usage notes.

## Known limitations

- Treasury controls the reporting schedule and may revise historical values.
- Aggregate categories and individual security categories coexist. They should
  not be summed without understanding the source hierarchy.
- Passing checks confirm collection integrity against the declared contract;
  they do not independently audit Treasury's underlying calculations.
- These are validation results for a historical snapshot, not evidence of current adoption or a claim of independent financial accuracy.

## Contributing

Bug reports, endpoint-specific examples, reproducible failing fixtures, and
validation improvements are welcome. Please see [CONTRIBUTING.md](CONTRIBUTING.md).
