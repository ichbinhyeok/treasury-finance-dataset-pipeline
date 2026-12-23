"""Fetch complete Fiscal Data API results with explicit pagination checks."""

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

BASE_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
_ENDPOINT = re.compile(r"v[12]/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*")


def endpoint_url(endpoint: str) -> str:
    """Resolve a versioned endpoint path on the official Treasury API only."""
    if not _ENDPOINT.fullmatch(endpoint):
        raise ValueError("Expected a relative Fiscal Data endpoint, e.g. v2/accounting/od/avg_interest_rates")
    return BASE_URL + endpoint


def fetch_json(url: str, retries: int = 3, timeout: int = 30) -> dict[str, Any]:
    """Retry transient HTTP/network failures, but not permanent HTTP errors."""
    if not 1 <= retries <= 5 or timeout <= 0:
        raise ValueError("retries must be 1..5 and timeout must be positive")
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "TreasuryFiscalDataToolkit/0.1"}
    )
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object from Fiscal Data")
            return payload
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429) and not 500 <= exc.code <= 599:
                raise RuntimeError(f"Fiscal Data HTTP {exc.code}: {exc.reason}") from exc
            last_error = exc
        except (
            urllib.error.URLError, TimeoutError, ConnectionError,
            http.client.HTTPException, json.JSONDecodeError,
        ) as exc:
            last_error = exc
        if attempt + 1 < retries:
            time.sleep(2**attempt)
    raise RuntimeError(f"API request failed after {retries} attempts: {last_error}") from last_error


def collect_pages(
    request_page: Callable[[int], dict[str, Any]],
    page_size: int,
    max_pages: int = 1000,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Collect pages, rejecting inconsistent counts and incomplete snapshots."""
    if not 1 <= page_size <= 10_000:
        raise ValueError("page_size must be between 1 and 10000")
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    rows: list[dict[str, Any]] = []
    expected_total: int | None = None
    first_meta: dict[str, Any] = {}
    for page in range(1, max_pages + 1):
        payload = request_page(page)
        if not isinstance(payload, dict):
            raise ValueError("Schema drift: API response is not an object")
        page_rows, meta = payload.get("data"), payload.get("meta")
        if not isinstance(page_rows, list) or not all(isinstance(row, dict) for row in page_rows):
            raise ValueError("Schema drift: API response does not contain a list of objects")
        if not isinstance(meta, dict) or "total-count" not in meta:
            raise ValueError("Missing API meta.total-count; cannot verify completeness")
        try:
            count = int(str(meta["total-count"]))
        except (ValueError, TypeError) as exc:
            raise ValueError("Invalid API meta.total-count") from exc
        if count < 0:
            raise ValueError("Negative API meta.total-count")
        if expected_total is None:
            expected_total, first_meta = count, dict(meta)
            if count > page_size * max_pages:
                raise ValueError("Dataset exceeds max_pages; narrow the filter or increase max_pages")
        elif count != expected_total:
            raise ValueError("API total-count changed during pagination; retry collection")
        if len(page_rows) > page_size:
            raise ValueError("API returned more rows than the requested page size")
        rows.extend(page_rows)
        if len(rows) > expected_total:
            raise ValueError("Collected more rows than API total-count")
        if len(rows) == expected_total:
            return rows, {
                "api_meta": first_meta,
                "pages_requested": page,
                "expected_total_rows": expected_total,
            }
        if not page_rows or len(page_rows) < page_size:
            raise ValueError("API ended pagination before the advertised total-count")
    raise ValueError("Reached max_pages before collecting the complete dataset")


class FiscalDataClient:
    """Fetch one documented Fiscal Data endpoint with optional filters and fields.

    Supply a stable sort that uniquely orders rows when possible. The live API
    does not provide a point-in-time transaction across all pages.
    """

    def __init__(self, *, page_size: int = 1000, retries: int = 3, timeout: int = 30,
                 max_pages: int = 1000):
        if not 1 <= page_size <= 10_000 or not 1 <= retries <= 5 or timeout <= 0 or max_pages < 1:
            raise ValueError("Invalid page_size, retries, timeout or max_pages")
        self.page_size = page_size
        self.retries = retries
        self.timeout = timeout
        self.max_pages = max_pages

    def collect(
        self, endpoint: str, *, sort: str, fields: str | None = None,
        filter: str | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Return raw JSON rows and metadata; no type conversion is inferred."""
        if not sort or not sort.strip():
            raise ValueError("A stable sort is required for complete pagination")
        url = endpoint_url(endpoint)
        query = {"sort": sort}
        if fields is not None:
            query["fields"] = fields
        if filter is not None:
            query["filter"] = filter

        def request_page(page: int) -> dict[str, Any]:
            params = {**query, "page[number]": str(page), "page[size]": str(self.page_size)}
            return fetch_json(
                f"{url}?{urllib.parse.urlencode(params)}",
                retries=self.retries, timeout=self.timeout,
            )

        rows, metadata = collect_pages(request_page, self.page_size, self.max_pages)
        return rows, {
            **metadata,
            "source_url": url,
            "query": query,
        }
