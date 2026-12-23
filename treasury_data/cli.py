"""Command-line interface for collecting and validating Fiscal Data exports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .client import FiscalDataClient
from .export import export_dataset, verify_dataset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="treasury-data", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    rates = commands.add_parser("rates", help="Collect the full Treasury interest-rate dataset")
    rates.add_argument("--output-dir", type=Path, required=True)
    rates.add_argument("--page-size", type=int, default=1000)
    validate = commands.add_parser("validate", help="Revalidate a Treasury interest-rate bundle offline")
    validate.add_argument("--output-dir", type=Path, required=True)
    verify = commands.add_parser("verify", help="Revalidate a generic fetch bundle offline")
    verify.add_argument("--output-dir", type=Path, required=True)
    fetch = commands.add_parser("fetch", help="Fetch another documented Fiscal Data endpoint")
    fetch.add_argument("endpoint", help="Relative endpoint, e.g. v2/accounting/od/avg_interest_rates")
    fetch.add_argument("--sort", required=True, help="Stable comma-separated API sort fields")
    fetch.add_argument("--filter", help="Fiscal Data filter expression")
    fetch.add_argument("--fields", help="Comma-separated API field names")
    fetch.add_argument("--key", action="append", default=[], help="Unique key field; repeat for compound keys")
    fetch.add_argument("--required", action="append", default=[], help="Non-null field; repeat as needed")
    fetch.add_argument("--page-size", type=int, default=1000)
    fetch.add_argument("--max-pages", type=int, default=1000)
    fetch.add_argument("--output-dir", type=Path, required=True, help="New directory for export")
    args = parser.parse_args(argv)
    try:
        if args.command == "rates":
            from collect_treasury_rates import collect_all, normalize, write_outputs
            if args.output_dir.exists():
                raise FileExistsError(f"Output directory already exists: {args.output_dir}")
            raw, metadata = collect_all(args.page_size)
            rows, quality = normalize(raw)
            write_outputs(args.output_dir, raw, rows, quality, metadata)
            result = {"status": quality["status"], "rows": len(rows)}
        elif args.command == "validate":
            from validate_artifacts import validate as validate_rates
            result = validate_rates(args.output_dir)
        elif args.command == "verify":
            result = verify_dataset(args.output_dir)
        else:
            client = FiscalDataClient(page_size=args.page_size, max_pages=args.max_pages)
            rows, metadata = client.collect(args.endpoint, sort=args.sort, filter=args.filter, fields=args.fields)
            result = export_dataset(args.output_dir, rows, metadata,
                                    key_fields=tuple(args.key), required_fields=tuple(args.required))
        print(json.dumps(result))
        return 0
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        print(f"treasury-data: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
