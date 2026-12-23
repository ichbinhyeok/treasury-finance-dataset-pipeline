import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from treasury_data import FiscalDataClient, audit_rows, export_dataset, verify_dataset
from treasury_data.client import collect_pages, endpoint_url, fetch_json
from treasury_data.cli import main


def payload(rows, total):
    return {"data": rows, "meta": {"total-count": total}}


class ClientTests(unittest.TestCase):
    def test_pages_and_query_parameters(self):
        client = FiscalDataClient(page_size=2)
        with patch("treasury_data.client.fetch_json", side_effect=[
            payload([{"id": "1"}, {"id": "2"}], 3),
            payload([{"id": "3"}], 3),
        ]) as fetch:
            rows, meta = client.collect("v2/accounting/od/avg_interest_rates",
                                        sort="id", filter="id:gte:1", fields="id")
        self.assertEqual(len(rows), 3)
        self.assertEqual(meta["pages_requested"], 2)
        self.assertEqual(meta["expected_total_rows"], 3)
        self.assertIn("filter=id%3Agte%3A1", fetch.call_args_list[0].args[0])
        self.assertIn("page%5Bnumber%5D=2", fetch.call_args_list[1].args[0])

    def test_rejects_external_or_traversal_endpoint(self):
        for endpoint in ["https://example.org/v1/a", "v2/../a", "v1/a?sort=x", "/v1/a"]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                endpoint_url(endpoint)

    def test_requires_sort(self):
        with self.assertRaisesRegex(ValueError, "stable sort"):
            FiscalDataClient().collect("v1/a", sort="")

    def test_rejects_missing_total(self):
        with self.assertRaisesRegex(ValueError, "total-count"):
            collect_pages(lambda _: {"data": [{"id": 1}], "meta": {}}, 1)

    def test_rejects_changing_total(self):
        pages = iter([payload([{"id": 1}], 2), payload([{"id": 2}], 3)])
        with self.assertRaisesRegex(ValueError, "changed"):
            collect_pages(lambda _: next(pages), 1)

    def test_rejects_truncated_result(self):
        with self.assertRaisesRegex(ValueError, "before the advertised"):
            collect_pages(lambda _: payload([{"id": 1}], 3), 2)

    def test_rejects_oversized_page(self):
        with self.assertRaisesRegex(ValueError, "more rows"):
            collect_pages(lambda _: payload([{"id": 1}, {"id": 2}], 2), 1)

    def test_rejects_bad_row_type(self):
        with self.assertRaisesRegex(ValueError, "list of objects"):
            collect_pages(lambda _: payload(["bad"], 1), 1)

    def test_limit(self):
        with self.assertRaisesRegex(ValueError, "max_pages"):
            collect_pages(lambda _: payload([{"id": 1}], 4), 1, max_pages=2)

    def test_zero_results(self):
        rows, meta = collect_pages(lambda _: payload([], 0), 2)
        self.assertEqual(rows, [])
        self.assertEqual(meta["expected_total_rows"], 0)

    def test_permanent_http_failure_not_retried(self):
        exc = HTTPError("https://example.test", 404, "not found", {}, None)
        with patch("urllib.request.urlopen", side_effect=exc) as urlopen, self.assertRaisesRegex(RuntimeError, "404"):
            fetch_json("https://example.test")
        self.assertEqual(urlopen.call_count, 1)


class AuditTests(unittest.TestCase):
    def test_preserves_null_and_reports_unchecked_keys(self):
        result = audit_rows([{"id": "a", "value": "null"}])
        self.assertEqual(result["status"], "PASS_WITH_WARNINGS")
        self.assertEqual(result["null_counts"]["value"], 1)
        self.assertFalse(result["key_uniqueness_checked"])

    def test_duplicate_and_compound_keys(self):
        rows = [{"id": "a", "date": "1"}, {"id": "a", "date": "2"}]
        self.assertEqual(audit_rows(rows, key_fields=("id", "date"))["unique_key_count"], 2)
        with self.assertRaisesRegex(ValueError, "Duplicate key"):
            audit_rows(rows, key_fields=("id",))

    def test_missing_required_and_schema_drift(self):
        with self.assertRaisesRegex(ValueError, "Required value missing"):
            audit_rows([{"id": None}], required_fields=("id",))
        with self.assertRaisesRegex(ValueError, "Schema drift"):
            audit_rows([{"id": "a"}, {"other": "b"}])

    def test_blank_key(self):
        with self.assertRaisesRegex(ValueError, "Blank key"):
            audit_rows([{"id": "  "}], key_fields=("id",))

    def test_bundle_and_no_overwrite(self):
        from hashlib import sha256
        rows = [{"id": "a", "value": "3.706"}, {"id": "b", "value": None}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output"
            report = export_dataset(path, rows, {"expected_total_rows": 2}, key_fields=("id",))
            self.assertEqual(report["row_count"], 2)
            with (path / "data.csv").open(newline="") as handle:
                self.assertEqual(list(csv.DictReader(handle))[1]["value"], "")
            self.assertEqual([json.loads(x) for x in (path / "data.jsonl").read_text().splitlines()], rows)
            manifest = json.loads((path / "manifest.json").read_text())
            for name, entry in manifest["files"].items():
                data = (path / name).read_bytes()
                self.assertEqual(entry["sha256"], sha256(data).hexdigest())
                self.assertEqual(entry["bytes"], len(data))
            with self.assertRaises(FileExistsError):
                export_dataset(path, rows, {})

    def test_verify_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            export_dataset(path, [{"id": "1", "payload": {"name": "test"}, "flag": True}], {})
            self.assertEqual(verify_dataset(path)["files_hashed"], 4)
            (path / "data.csv").write_text("tampered")
            with self.assertRaisesRegex(ValueError, "integrity mismatch"):
                verify_dataset(path)

    def test_failed_export_leaves_no_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output"
            with self.assertRaisesRegex(ValueError, "total-count"):
                export_dataset(path, [{"id": "1"}], {"expected_total_rows": 2})
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])


class CliTests(unittest.TestCase):
    def test_generic_cli_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data"
            with patch("treasury_data.client.FiscalDataClient.collect",
                       return_value=([{"id": "1"}], {"expected_total_rows": 1})), contextlib.redirect_stdout(io.StringIO()):
                result = main(["fetch", "v1/some/dataset", "--sort", "id", "--key", "id",
                               "--output-dir", str(path)])
            self.assertEqual(result, 0)
            self.assertTrue((path / "quality_report.json").exists())

    def test_cli_failure_returns_nonzero(self):
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            result = main(["fetch", "https://example.org", "--sort", "id", "--output-dir", "unused"])
        self.assertEqual(result, 1)
        self.assertIn("relative Fiscal Data endpoint", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
