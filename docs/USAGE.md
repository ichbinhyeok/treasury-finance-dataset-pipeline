# User guide

## What problem this solves

Fiscal Data provides public financial datasets in a documented HTTP API. A
single response can contain only one page. This library makes full collection
and file verification explicit so that an analysis is not silently based on
an incomplete or modified export.

## Select an endpoint

Find the endpoint path, available fields and filter syntax in the
[official API documentation](https://fiscaldata.treasury.gov/api-documentation/).
Pass a relative path starting with v1/ or v2/; the client resolves it under
Treasury's official HTTPS API. Arbitrary URLs, query strings and traversal
paths are rejected. API filters and sorts are encoded as query parameters.

Choose a stable sort with a unique tie-breaker when available.
Use repeated --key flags (CLI) or key_fields (Python) when the data has a
known unique key. If the key contains blanks or repeats, the export fails.
Repeated --required flags allow additional non-null requirements.
If the dataset allows non-key nulls, those values are retained and counted.

The generic API returns raw JSON objects. It does not infer units, currencies,
dates or numeric conversions. For the specialized rates pipeline, interest
rates are decimal percentages, not fractions.

## Worked example: download historical daily federal debt

Treasury's [Debt to the Penny dataset](https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/)
contains daily public debt and government account holdings. For a small,
bounded example, request the first two months of 2025 and select the
date and total outstanding amount:

```bash
treasury-data fetch v2/accounting/od/debt_to_penny \
  --sort record_date \
  --filter 'record_date:gte:2025-01-01,record_date:lt:2025-03-01' \
  --fields record_date,tot_pub_debt_out_amt \
  --key record_date --required tot_pub_debt_out_amt \
  --page-size 7 \
  --output-dir ./debt-2025
treasury-data verify --output-dir ./debt-2025
```

The small page size exercises multi-page collection. The output is raw
official data with a verifiable manifest, suitable for loading into a
notebook or comparing with another source. Do not infer missing weekend
or holiday observations; the data is published on business days.

## Reuse data

```python
import csv

with open("filtered-rates/data.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
    print(rows[0])
```

Or load the JSONL into any tool that supports newline-delimited JSON.
For a portable audit bundle, keep all files together.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Missing or inconsistent total-count | Check the endpoint; retry if it was updated while collecting. |
| Duplicate key | Confirm the grain and key fields; include all fields needed to distinguish rows. |
| Empty result | Review the filter and date range. An empty generic export is intentionally rejected. |
| Max pages exceeded | Narrow the date filter or increase --max-pages with care. |
| SHA-256 mismatch | Re-download the bundle or recollect; do not ignore the mismatch. |
| Permanent HTTP error | Check that the endpoint and query fields are documented. |

Retries are bounded. The API may revise data during pagination; count checks
and unique keys detect some but not every inconsistency. The client does not
claim transaction-level snapshots. Use timestamped source metadata and a
stable filter; compare independently when accuracy matters. Large datasets
are held in memory and are not suited to unlimited downloads.

The hash manifest detects file changes relative to that manifest. It is not a
digital signature or proof of the source's truth. Use the official data and
review source terms, units, and reporting caveats. CSV exports preserve raw
content; sanitize untrusted formula-like text before spreadsheet import.
