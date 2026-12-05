"""Synthetic API contracts and secret-handling tests, not live-provider evidence."""
import traceback

import httpx
import pytest
from pydantic import ValidationError

from astropaperhub.providers import (
    Provider, ProviderError, ProviderSettings, SearchRequest, search,
)

TOKEN = "unit-test-secret-not-a-real-key"
SECRET_NAMES = ("ADS_API_KEY", "OPENALEX_API_KEY", "SEMANTIC_SCHOLAR_API_KEY")


@pytest.fixture(autouse=True)
def isolated_provider_env(monkeypatch):
    for name in (*SECRET_NAMES, "APH_METADATA_PROVIDER"):
        monkeypatch.delenv(name, raising=False)


def settings_for(provider):
    return ProviderSettings(APH_METADATA_PROVIDER=provider,
                            **{f"{provider}_api_key": TOKEN})


@pytest.mark.parametrize("provider,header,host,param,payload", [
    ("ads", "Authorization", "api.adsabs.harvard.edu", "q",
     {"response": {"docs": [{"bibcode": "TEST-ID", "title": ["Test galaxy"], "year": "2024"}]}}),
    ("openalex", "Authorization", "api.openalex.org", "search",
     {"results": [{"id": "https://openalex.org/W123", "display_name": "Test galaxy", "publication_year": 2024}]}),
    ("semantic_scholar", "x-api-key", "api.semanticscholar.org", "query",
     {"data": [{"paperId": "test-id", "title": "Test galaxy", "year": 2024, "url": "https://www.semanticscholar.org/paper/test-id"}]}),
])
def test_provider_switching_and_header_only_auth(provider, header, host, param, payload):
    requests = []

    def handle(request):
        requests.append(request)
        assert request.url.scheme == "https"
        assert request.url.host == host
        assert request.url.params[param] == "galaxy"
        assert TOKEN not in str(request.url)
        assert "api_key" not in request.url.params
        assert request.headers[header] == (TOKEN if header == "x-api-key" else f"Bearer {TOKEN}")
        other_header = "Authorization" if header == "x-api-key" else "x-api-key"
        assert other_header not in request.headers
        return httpx.Response(200, json=payload)

    result = search(SearchRequest(query="galaxy"), settings_for(provider),
                    transport=httpx.MockTransport(handle))
    assert result.provider == Provider(provider)
    assert result.papers[0].title == "Test galaxy"
    assert result.papers[0].year == 2024
    assert len(requests) == 1
    assert TOKEN not in result.model_dump_json()


def test_rotation_redaction_and_no_dotenv(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(f"ADS_API_KEY={TOKEN}\n")
    assert ProviderSettings().ads_api_key is None
    monkeypatch.setenv("ADS_API_KEY", TOKEN)
    first = ProviderSettings()
    assert first.key_for(Provider.ADS).get_secret_value() == TOKEN
    assert TOKEN not in repr(first)
    assert TOKEN not in first.model_dump_json()
    monkeypatch.setenv("ADS_API_KEY", "replacement-test-key")
    assert ProviderSettings().key_for(Provider.ADS).get_secret_value() == "replacement-test-key"


@pytest.mark.parametrize("value", [None, ""])
def test_missing_key_fails_before_network(value):
    config = ProviderSettings(ads_api_key=value)
    with pytest.raises(ValueError, match="ADS_API_KEY"):
        search(SearchRequest(query="galaxy"), config)


def test_malformed_key_validation_does_not_print_input():
    with pytest.raises(ValidationError) as error:
        ProviderSettings(ads_api_key=f"{TOKEN}\n")
    assert TOKEN not in str(error.value)


@pytest.mark.parametrize("status", [302, 401, 403, 429, 503])
def test_http_failures_never_become_empty_results_or_leak(status):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status, text=TOKEN,
                              headers={"location": "https://untrusted.invalid/steal"})

    with pytest.raises(ProviderError, match=f"HTTP {status}"):
        try:
            search(SearchRequest(query="galaxy"), settings_for("ads"),
                   transport=httpx.MockTransport(handle))
        except ProviderError:
            assert TOKEN not in traceback.format_exc()
            raise
    assert len(calls) == 1  # No redirects, retries, or silent provider fallback.


@pytest.mark.parametrize("exception", [httpx.ConnectError, httpx.ReadTimeout])
def test_transport_failures_redact_messages(exception):
    def handle(request):
        raise exception(TOKEN, request=request)

    with pytest.raises(ProviderError, match=exception.__name__):
        try:
            search(SearchRequest(query="galaxy"), settings_for("ads"),
                   transport=httpx.MockTransport(handle))
        except ProviderError:
            assert TOKEN not in traceback.format_exc()
            raise


@pytest.mark.parametrize("body", [TOKEN, '{"response":{"docs":"' + TOKEN + '"}}'])
def test_invalid_response_does_not_print_body(body):
    with pytest.raises(ProviderError, match="invalid response"):
        try:
            search(SearchRequest(query="galaxy"), settings_for("ads"),
                   transport=httpx.MockTransport(lambda request: httpx.Response(200, text=body)))
        except ProviderError:
            assert TOKEN not in traceback.format_exc()
            raise


def test_real_empty_response_is_distinct_from_failure():
    result = search(SearchRequest(query="galaxy"), settings_for("ads"),
                    transport=httpx.MockTransport(lambda request: httpx.Response(
                        200, json={"response": {"docs": []}})))
    assert result.papers == []


@pytest.mark.parametrize("query,limit", [(" ", 1), ("galaxy", 0), ("galaxy", 21)])
def test_request_boundary(query, limit):
    with pytest.raises(ValidationError):
        SearchRequest(query=query, limit=limit)
