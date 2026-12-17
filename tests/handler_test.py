import json

import pytest
import requests

from ipinfo import handler_utils
from ipinfo.cache.default import DefaultCache
from ipinfo.details import Details
from ipinfo.error import APIError
from ipinfo.exceptions import RequestQuotaExceededError
from ipinfo.handler import Handler


def test_init():
    token = "mytesttoken"
    handler = Handler(token)
    assert handler.access_token == token
    assert isinstance(handler.cache, DefaultCache)
    assert "US" in handler.countries


def test_headers():
    token = "mytesttoken"
    handler = Handler(token, headers={"custom_field": "yes"})
    headers = handler_utils.get_headers(token, handler.headers)

    assert "user-agent" in headers
    assert "accept" in headers
    assert "authorization" in headers
    assert "custom_field" in headers


@pytest.mark.parametrize(
    (
        "mock_resp_status_code",
        "mock_resp_headers",
        "mock_resp_error_msg",
        "expected_error_json",
    ),
    [
        pytest.param(
            503,
            {"Content-Type": "text/plain"},
            b"Service Unavailable",
            {"error": "Service Unavailable"},
            id="5xx_not_json",
        ),
        pytest.param(
            403,
            {"Content-Type": "application/json"},
            b'{"message": "missing token"}',
            {"message": "missing token"},
            id="4xx_json",
        ),
        pytest.param(
            400,
            {"Content-Type": "application/json"},
            b'{"message": "missing field"}',
            {"message": "missing field"},
            id="400",
        ),
    ],
)
def test_get_details_error(
    monkeypatch,
    mock_resp_status_code,
    mock_resp_headers,
    mock_resp_error_msg,
    expected_error_json,
):
    def mock_get(*args, **kwargs):
        response = requests.Response()
        response.status_code = mock_resp_status_code
        response.headers = mock_resp_headers
        response._content = mock_resp_error_msg
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    token = "mytesttoken"
    handler = Handler(token)

    with pytest.raises(APIError) as exc_info:
        handler.getDetails("8.8.8.8")
    assert exc_info.value.error_code == mock_resp_status_code
    assert exc_info.value.error_json == expected_error_json


def test_get_details_quota_error(monkeypatch):
    def mock_get(*args, **kwargs):
        response = requests.Response()
        response.status_code = 429
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    token = "mytesttoken"
    handler = Handler(token)

    with pytest.raises(RequestQuotaExceededError):
        handler.getDetails("8.8.8.8")


#############
# MAP TESTS
#############

# Disabled temporarily
#
# def test_get_map():
#     handler = Handler()
#     mapUrl = handler.getMap(open("tests/map-ips.txt").read().splitlines())
#     print(f"got URL={mapUrl}")


#############
# BOGON TESTS
#############


def test_bogon_details():
    token = "mytesttoken"
    handler = Handler(token)
    details = handler.getDetails("127.0.0.1")
    assert isinstance(details, Details)
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}


def test_iterative_bogon_details():
    token = "mytesttoken"
    handler = Handler(token)
    details = next(handler.getBatchDetailsIter(["127.0.0.1"]))
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}


def test_iterative_bogons_only():
    handler = Handler("mytesttoken")
    results = list(handler.getBatchDetailsIter(["127.0.0.1", "10.0.0.1"]))
    assert [details.ip for details in results] == ["127.0.0.1", "10.0.0.1"]


def test_iterative_cached_details(monkeypatch):
    dumps = json.dumps

    def mock_post(url, json=None, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = dumps(
            {ip: {"ip": ip, "country": "US"} for ip in json}
        ).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("mytesttoken")
    assert len(list(handler.getBatchDetailsIter(["1.1.1.1"]))) == 1
    # fully cached
    results = list(handler.getBatchDetailsIter(["1.1.1.1"]))
    assert [details["ip"] for details in results] == ["1.1.1.1"]
    # partially cached
    results = list(handler.getBatchDetailsIter(["1.1.1.1", "8.8.8.8"]))
    assert [details["ip"] for details in results] == ["1.1.1.1", "8.8.8.8"]
    assert [details["country_name"] for details in results] == ["United States"] * 2


def _batch_response(status_code, ips=()):
    """A /batch response with one record per IP."""
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps({ip: {"ip": ip} for ip in ips}).encode()
    return response


@pytest.mark.parametrize(
    ("status_code", "expected_error"),
    [(500, requests.HTTPError), (429, RequestQuotaExceededError)],
)
def test_iterative_http_error(monkeypatch, status_code, expected_error):
    monkeypatch.setattr(
        requests, "post", lambda *args, **kwargs: _batch_response(status_code)
    )
    handler = Handler("mytesttoken")
    with pytest.raises(expected_error):
        list(handler.getBatchDetailsIter(["8.8.8.8"]))


@pytest.mark.parametrize("status_code", [500, 429])
def test_iterative_http_error_without_raise_on_fail(monkeypatch, status_code):
    """With raise_on_fail off, it yields the batches that succeeded, then stops."""
    responses = iter([_batch_response(200, ["8.8.8.8"]), _batch_response(status_code)])
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: next(responses))
    handler = Handler("mytesttoken")
    results = handler.getBatchDetailsIter(
        ["8.8.8.8", "1.1.1.1"], batch_size=1, raise_on_fail=False
    )
    assert [details["ip"] for details in results] == ["8.8.8.8"]


#################
# RESPROXY TESTS
#################


def test_get_resproxy(monkeypatch):
    def mock_get(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = b'{"ip": "175.107.211.204", "last_seen": "2025-01-20", "percent_days_seen": 0.85, "service": "example_service"}'
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    token = "test_token"
    handler = Handler(token)
    details = handler.getResproxy("175.107.211.204")
    assert isinstance(details, Details)
    assert details.ip == "175.107.211.204"
    assert details.last_seen == "2025-01-20"
    assert details.percent_days_seen == 0.85
    assert details.service == "example_service"


def test_get_resproxy_caching(monkeypatch):
    call_count = 0

    def mock_get(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = b'{"ip": "175.107.211.204", "last_seen": "2025-01-20", "percent_days_seen": 0.85, "service": "example_service"}'
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    token = "test_token"
    handler = Handler(token)
    # First call should hit the API
    details1 = handler.getResproxy("175.107.211.204")
    # Second call should hit the cache
    details2 = handler.getResproxy("175.107.211.204")
    assert details1.ip == details2.ip
    # Verify only one API call was made (second was cached)
    assert call_count == 1


def test_get_resproxy_empty(monkeypatch):
    def mock_get(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = b"{}"
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    token = "test_token"
    handler = Handler(token)
    details = handler.getResproxy("8.8.8.8")
    assert isinstance(details, Details)
    assert details.all == {}


def test_get_batch_details_with_resproxy(monkeypatch):
    """Prefixed lookups like 'resproxy/IP' should not crash in getBatchDetails."""
    mock_api_response = {
        "resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "example"},
        "8.8.8.8": {"ip": "8.8.8.8", "country": "US"},
    }

    def mock_post(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = json.dumps(mock_api_response).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("test_token")
    result = handler.getBatchDetails(["resproxy/1.2.3.4", "8.8.8.8"])
    assert "resproxy/1.2.3.4" in result
    assert "8.8.8.8" in result


def test_get_batch_details_resproxy_skips_bogon(monkeypatch):
    """'resproxy/127.0.0.1' should NOT be treated as a bogon."""
    posted_data = []

    def mock_post(*args, **kwargs):
        posted_data.append(kwargs.get("json", []))
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = json.dumps(
            {"resproxy/127.0.0.1": {"ip": "127.0.0.1"}}
        ).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("test_token")
    result = handler.getBatchDetails(["resproxy/127.0.0.1"])

    # The prefixed string should have been sent to the API, not treated as bogon
    assert len(posted_data) == 1
    assert "resproxy/127.0.0.1" in posted_data[0]
    assert "resproxy/127.0.0.1" in result
    # Should NOT have bogon flag
    assert result["resproxy/127.0.0.1"].get("bogon") is None


def test_get_batch_details_resproxy_caching(monkeypatch):
    """Prefixed lookups should be cached after the first batch call."""
    call_count = 0

    def mock_post(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = json.dumps(
            {"resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "example"}}
        ).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("test_token")

    # First call should hit the API
    result1 = handler.getBatchDetails(["resproxy/1.2.3.4"])
    assert "resproxy/1.2.3.4" in result1

    # Second call should use cache, no additional API call
    result2 = handler.getBatchDetails(["resproxy/1.2.3.4"])
    assert "resproxy/1.2.3.4" in result2
    assert call_count == 1


def test_get_batch_details_iter_with_resproxy(monkeypatch):
    """getBatchDetailsIter should handle prefixed lookups without crashing."""

    def mock_post(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = json.dumps(
            {"resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "example"}}
        ).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("test_token")
    results = list(handler.getBatchDetailsIter(["resproxy/1.2.3.4"]))
    assert len(results) > 0


def test_get_batch_details_mixed_resproxy_and_bogon(monkeypatch):
    """Mixing prefixed lookups, plain IPs, and bogons in one batch call."""

    def mock_post(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response._content = json.dumps(
            {
                "resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "ex"},
                "8.8.8.8": {"ip": "8.8.8.8", "country": "US"},
            }
        ).encode()
        return response

    monkeypatch.setattr(requests, "post", mock_post)
    handler = Handler("test_token")
    result = handler.getBatchDetails(["resproxy/1.2.3.4", "8.8.8.8", "127.0.0.1"])
    assert "resproxy/1.2.3.4" in result
    assert "8.8.8.8" in result
    assert "127.0.0.1" in result
    bogon_result = result["127.0.0.1"]
    assert isinstance(bogon_result, Details)
    assert bogon_result.bogon is True


@pytest.mark.parametrize(
    "details", [{"ip": "1.2.3.4"}, {"ip": "1.2.3.4", "country": None}]
)
def test_format_details_without_country(details):
    handler = Handler()
    handler_utils.format_details(
        details,
        handler.countries,
        handler.eu_countries,
        handler.countries_flags,
        handler.countries_currencies,
        handler.continents,
    )
    assert details["isEU"] is False
    assert "country_flag_url" not in details
