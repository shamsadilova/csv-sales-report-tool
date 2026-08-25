"""The API is replaced by a fake session, so these tests never touch the network."""

import json

import pytest
import requests

from salesreport.errors import RateApiError
from salesreport.rates import RateProvider


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text_body=None):
        self.status_code = status_code
        self._payload = payload
        self._text_body = text_body

    def json(self):
        if self._text_body is not None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """Returns the queued responses one by one and counts the calls."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        item = self.responses.pop(0) if self.responses else self.responses[-1]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("salesreport.rates.time.sleep", lambda seconds: None)


@pytest.fixture
def cache_path(tmp_path):
    return tmp_path / "rates.json"


def provider(session, cache_path, **kwargs):
    return RateProvider(session=session, cache_file=cache_path, **kwargs)


def test_successful_fetch_and_conversion(cache_path):
    session = FakeSession(FakeResponse(payload={"base": "EUR", "rates": {"USD": 1.1, "GBP": 0.85}}))
    rate_provider = provider(session, cache_path)

    assert rate_provider.rate("USD") == 1.1
    assert rate_provider.rate("EUR") == 1.0
    assert rate_provider.convert(110.0, "USD") == 100.0
    assert session.calls == 1  # rates are only fetched once


def test_unknown_currency(cache_path):
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))
    with pytest.raises(RateApiError, match="No exchange rate"):
        provider(session, cache_path).rate("JPY")


def test_retries_on_server_error_then_succeeds(cache_path):
    session = FakeSession(
        FakeResponse(status_code=503),
        FakeResponse(status_code=500),
        FakeResponse(payload={"rates": {"USD": 1.2}}),
    )
    assert provider(session, cache_path).rate("USD") == 1.2
    assert session.calls == 3


def test_gives_up_after_three_tries(cache_path):
    session = FakeSession(*[FakeResponse(status_code=503)] * 3)

    with pytest.raises(RateApiError, match="after 3 tries"):
        provider(session, cache_path).load()
    assert session.calls == 3


def test_client_error_is_not_retried(cache_path):
    session = FakeSession(FakeResponse(status_code=404))

    with pytest.raises(RateApiError, match="answered 404"):
        provider(session, cache_path).load()
    assert session.calls == 1


def test_network_error_is_retried(cache_path):
    session = FakeSession(
        requests.ConnectionError("no route to host"),
        requests.Timeout("too slow"),
        FakeResponse(payload={"rates": {"USD": 1.05}}),
    )
    assert provider(session, cache_path).rate("USD") == 1.05


def test_response_that_is_not_json(cache_path):
    session = FakeSession(FakeResponse(text_body="<html>maintenance</html>"))
    with pytest.raises(RateApiError, match="did not return JSON"):
        provider(session, cache_path).load()


@pytest.mark.parametrize("payload", [{}, {"rates": {}}, {"rates": "nope"}])
def test_response_without_usable_rates(cache_path, payload):
    session = FakeSession(FakeResponse(payload=payload))
    with pytest.raises(RateApiError):
        provider(session, cache_path).load()


def test_one_broken_rate_entry_is_ignored(cache_path):
    session = FakeSession(FakeResponse(payload={"rates": {"USD": "nan-ish", "GBP": 0.85}}))
    rates = provider(session, cache_path).load()

    assert "USD" not in rates
    assert rates["GBP"] == 0.85


def test_rates_are_cached_on_disk(cache_path):
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))
    provider(session, cache_path).load()

    assert cache_path.exists()
    cached = json.loads(cache_path.read_text())
    assert cached["base"] == "EUR"
    assert cached["rates"]["USD"] == 1.1

    # a second provider reads the file instead of calling the API
    second_session = FakeSession(FakeResponse(status_code=500))
    assert provider(second_session, cache_path).rate("USD") == 1.1
    assert second_session.calls == 0


def test_stale_cache_is_refetched(cache_path):
    cache_path.write_text(json.dumps({"base": "EUR", "fetched_at": 0, "rates": {"USD": 9.9}}))
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))

    assert provider(session, cache_path).rate("USD") == 1.1


def test_cache_for_another_base_currency_is_ignored(cache_path):
    cache_path.write_text(json.dumps({"base": "USD", "fetched_at": 9e9, "rates": {"EUR": 0.9}}))
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))

    assert provider(session, cache_path, base="EUR").rate("USD") == 1.1
    assert session.calls == 1


def test_corrupt_cache_file_is_refetched(cache_path):
    cache_path.write_text("{ this is not json")
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))

    assert provider(session, cache_path).rate("USD") == 1.1


def test_offline_without_cache_explains_itself(cache_path):
    session = FakeSession(FakeResponse(payload={"rates": {"USD": 1.1}}))

    with pytest.raises(RateApiError, match="--offline"):
        provider(session, cache_path, offline=True).load()
    assert session.calls == 0
