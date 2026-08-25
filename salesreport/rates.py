"""Exchange rates from a public API, with a local cache.

Sales files arrive in EUR, USD and GBP, and the report has to be in one
currency. The API is the frankfurter.app free endpoint (no key needed).

Two things I care about here: a failed request must not crash the whole report,
and running the tool twice in a day must not make the same call twice.
"""

import json
import time
from pathlib import Path

import requests

from .errors import RateApiError

API_URL = "https://api.frankfurter.app/latest"
CACHE_FILE = Path.home() / ".cache" / "salesreport" / "rates.json"
CACHE_MAX_AGE = 60 * 60 * 12  # half a day is plenty for a daily report
TIMEOUT = 5
RETRIES = 3


class RateProvider:
    """Wraps the HTTP call so the report code never touches `requests`.

    `session` is injectable, which is how the tests replace it with a fake.
    """

    converts = True

    def __init__(self, base="EUR", session=None, cache_file=CACHE_FILE, offline=False):
        self.base = base.upper()
        self.session = session or requests.Session()
        self.cache_file = Path(cache_file)
        self.offline = offline
        self._rates = None

    # --- public ------------------------------------------------------------

    def rate(self, currency: str) -> float:
        currency = currency.upper()
        if currency == self.base:
            return 1.0

        rates = self.load()
        if currency not in rates:
            raise RateApiError(f"No exchange rate available for {currency}.")
        return rates[currency]

    def convert(self, amount: float, currency: str) -> float:
        return round(amount / self.rate(currency), 2)

    def load(self) -> dict:
        if self._rates is not None:
            return self._rates

        cached = self._read_cache()
        if cached is not None:
            self._rates = cached
            return cached

        if self.offline:
            raise RateApiError(
                "No cached rates and --offline was given; run without --offline once."
            )

        self._rates = self._fetch()
        self._write_cache(self._rates)
        return self._rates

    # --- internals ---------------------------------------------------------

    def _fetch(self) -> dict:
        last_error = None
        for attempt in range(1, RETRIES + 1):
            try:
                response = self.session.get(
                    API_URL, params={"base": self.base}, timeout=TIMEOUT
                )
            except requests.RequestException as exc:
                last_error = f"network error ({exc.__class__.__name__})"
            else:
                if response.status_code == 200:
                    return self._parse(response)
                # 429/5xx are worth retrying, 4xx are not
                if response.status_code < 500 and response.status_code != 429:
                    raise RateApiError(
                        f"The rate API answered {response.status_code}, giving up."
                    )
                last_error = f"HTTP {response.status_code}"

            if attempt < RETRIES:
                time.sleep(0.5 * attempt)  # simple backoff

        raise RateApiError(f"Could not reach the rate API after {RETRIES} tries: {last_error}.")

    def _parse(self, response) -> dict:
        try:
            payload = response.json()
        except ValueError:
            raise RateApiError("The rate API did not return JSON.")

        rates = payload.get("rates")
        if not isinstance(rates, dict) or not rates:
            raise RateApiError("The rate API response had no 'rates' object.")

        cleaned = {}
        for currency, value in rates.items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue  # ignore a single broken entry instead of failing
            if number > 0:
                cleaned[currency.upper()] = number

        if not cleaned:
            raise RateApiError("The rate API returned no usable rates.")

        cleaned[self.base] = 1.0
        return cleaned

    def _read_cache(self):
        if not self.cache_file.exists():
            return None
        try:
            payload = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None  # a corrupt cache is not an error, just refetch

        if payload.get("base") != self.base:
            return None
        if time.time() - payload.get("fetched_at", 0) > CACHE_MAX_AGE:
            return None
        rates = payload.get("rates")
        return rates if isinstance(rates, dict) and rates else None

    def _write_cache(self, rates: dict) -> None:
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            self.cache_file.write_text(
                json.dumps({"base": self.base, "fetched_at": time.time(), "rates": rates}),
                encoding="utf-8",
            )
        except OSError:
            pass  # not being able to cache is not worth failing the report over


class FixedRateProvider:
    """Used by --no-convert and by most of the tests: everything is 1:1."""

    converts = False

    def __init__(self, base="EUR"):
        self.base = base.upper()

    def rate(self, currency):
        return 1.0

    def convert(self, amount, currency):
        return round(amount, 2)
