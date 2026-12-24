import json

import pytest
import requests

from ipinfo import handler_utils
from ipinfo.cache.default import DefaultCache
from ipinfo.details import Details
from ipinfo.error import APIError
from ipinfo.exceptions import RequestQuotaExceededError
from ipinfo.handler_max import HandlerMax
from ipinfo.handler_plus import HandlerPlus

RES_PROXY_IP = "102.214.45.113"
NON_RES_PROXY_IP = "8.8.8.8"


def res_proxy_response():
    """Max response for a residential proxy IP (example from the Max docs)."""
    return {
        "ip": RES_PROXY_IP,
        "geo": {
            "city": "Zanzibar",
            "region": "Zanzibar Urban/West",
            "region_code": "15",
            "country": "Tanzania",
            "country_code": "TZ",
            "continent": "Africa",
            "continent_code": "AF",
            "latitude": -6.16394,
            "longitude": 39.19793,
            "timezone": "Africa/Dar_es_Salaam",
            "geoname_id": 148730,
            "radius": 20,
        },
        "as": {
            "asn": "AS328676",
            "name": "Zanzibar Information Communication Technology Infrastructure Agency (ZICTIA)",
            "domain": "zictia.go.tz",
            "type": "government",
            "last_changed": "2022-12-01",
        },
        "mobile": {},
        "anonymous": {
            "name": "ProxyScrape",
            "is_proxy": False,
            "is_relay": False,
            "is_tor": False,
            "is_vpn": False,
            "is_res_proxy": True,
            "last_seen": "2026-08-21",
            "percent_days_seen": 100,
        },
        "is_anonymous": True,
        "is_anycast": False,
        "is_hosting": False,
        "is_mobile": False,
        "is_satellite": False,
    }


def non_res_proxy_response():
    """Max response for an IP that is not a residential proxy."""
    return {
        "ip": NON_RES_PROXY_IP,
        "hostname": "dns.google",
        "geo": {
            "city": "Mountain View",
            "region": "California",
            "region_code": "CA",
            "country": "United States",
            "country_code": "US",
            "continent": "North America",
            "continent_code": "NA",
            "latitude": 37.4056,
            "longitude": -122.0775,
            "timezone": "America/Los_Angeles",
            "postal_code": "94043",
            "dma_code": "807",
            "geoname_id": 5375480,
            "radius": 1000,
        },
        "as": {
            "asn": "AS15169",
            "name": "Google LLC",
            "domain": "google.com",
            "type": "hosting",
            "last_changed": "2023-10-01",
        },
        "mobile": {},
        "anonymous": {
            "is_proxy": False,
            "is_relay": False,
            "is_tor": False,
            "is_vpn": False,
            "is_res_proxy": False,
        },
        "is_anonymous": False,
        "is_anycast": True,
        "is_hosting": True,
        "is_mobile": False,
        "is_satellite": False,
    }


def make_response(payload, status_code=200):
    response = requests.Response()
    response.status_code = status_code
    response.headers = {"Content-Type": "application/json"}
    response._content = json.dumps(payload).encode()
    return response


def test_init():
    token = "mytesttoken"
    handler = HandlerMax(token)
    assert handler.access_token == token
    assert isinstance(handler.cache, DefaultCache)
    assert "US" in handler.countries


def test_headers():
    token = "mytesttoken"
    handler = HandlerMax(token, headers={"custom_field": "yes"})
    headers = handler_utils.get_headers(token, handler.headers)

    assert "user-agent" in headers
    assert "accept" in headers
    assert "authorization" in headers
    assert "custom_field" in headers


@pytest.mark.parametrize(
    ("ip_address", "expected_url"),
    [
        pytest.param(
            NON_RES_PROXY_IP,
            "https://api.ipinfo.io/lookup/8.8.8.8",
            id="ip",
        ),
        pytest.param(None, "https://api.ipinfo.io/lookup/me", id="me"),
    ],
)
def test_get_details_request(monkeypatch, ip_address, expected_url):
    calls = []

    def mock_get(url, headers=None, **kwargs):
        calls.append({"url": url, "headers": headers, **kwargs})
        return make_response(non_res_proxy_response())

    monkeypatch.setattr(requests, "get", mock_get)
    handler = HandlerMax("mytesttoken", headers={"custom_field": "yes"})
    handler.getDetails(ip_address)

    assert len(calls) == 1
    assert calls[0]["url"] == expected_url
    assert calls[0]["headers"]["authorization"] == "Bearer mytesttoken"
    assert calls[0]["headers"]["custom_field"] == "yes"
    assert calls[0]["timeout"] == handler_utils.REQUEST_TIMEOUT_DEFAULT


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
    handler = HandlerMax("mytesttoken")

    with pytest.raises(APIError) as exc_info:
        handler.getDetails(NON_RES_PROXY_IP)
    assert exc_info.value.error_code == mock_resp_status_code
    assert exc_info.value.error_json == expected_error_json


def test_get_details_quota_error(monkeypatch):
    def mock_get(*args, **kwargs):
        response = requests.Response()
        response.status_code = 429
        return response

    monkeypatch.setattr(requests, "get", mock_get)
    handler = HandlerMax("mytesttoken")

    with pytest.raises(RequestQuotaExceededError):
        handler.getDetails(NON_RES_PROXY_IP)


######################
# RESIDENTIAL PROXY
######################


def test_get_details_res_proxy(monkeypatch):
    monkeypatch.setattr(
        requests, "get", lambda *a, **kw: make_response(res_proxy_response())
    )
    handler = HandlerMax("mytesttoken")
    details = handler.getDetails(RES_PROXY_IP)

    assert isinstance(details, Details)
    assert details.ip == RES_PROXY_IP
    assert details.is_anonymous is True
    assert details.anonymous["is_res_proxy"] is True
    assert details.anonymous["last_seen"] == "2026-08-21"
    assert details.anonymous["percent_days_seen"] == 100
    assert details.anonymous["name"] == "ProxyScrape"

    # Plus fields are still there and geo formatting was applied
    assert details.all["as"]["asn"] == "AS328676"
    assert details.mobile == {}
    assert details.geo["country_name"] == "Tanzania"
    assert details.geo["isEU"] is False
    assert details.geo["country_flag_url"].endswith("/TZ.svg")


def test_get_details_not_res_proxy(monkeypatch):
    monkeypatch.setattr(
        requests, "get", lambda *a, **kw: make_response(non_res_proxy_response())
    )
    handler = HandlerMax("mytesttoken")
    details = handler.getDetails(NON_RES_PROXY_IP)

    assert isinstance(details, Details)
    assert details.ip == NON_RES_PROXY_IP
    assert details.is_anonymous is False
    assert details.anonymous["is_res_proxy"] is False
    assert "last_seen" not in details.anonymous
    assert "percent_days_seen" not in details.anonymous
    assert details.geo["country_name"] == "United States"


#############
# CACHING
#############


def test_cache_key_is_namespaced(monkeypatch):
    call_count = 0

    def mock_get(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return make_response(res_proxy_response())

    monkeypatch.setattr(requests, "get", mock_get)
    handler = HandlerMax("mytesttoken")
    details1 = handler.getDetails(RES_PROXY_IP)
    details2 = handler.getDetails(RES_PROXY_IP)

    assert call_count == 1
    assert details2.anonymous == details1.anonymous
    assert handler_utils.cache_key(f"max:{RES_PROXY_IP}") in handler.cache
    assert handler_utils.cache_key(RES_PROXY_IP) not in handler.cache


def test_shared_cache_does_not_return_plus_data(monkeypatch):
    plus_response = res_proxy_response()
    del plus_response["anonymous"]["is_res_proxy"]
    del plus_response["anonymous"]["last_seen"]
    del plus_response["anonymous"]["percent_days_seen"]

    shared_cache = DefaultCache(maxsize=16, ttl=60)

    monkeypatch.setattr(requests, "get", lambda *a, **kw: make_response(plus_response))
    plus_details = HandlerPlus("mytesttoken", cache=shared_cache).getDetails(
        RES_PROXY_IP
    )
    assert "is_res_proxy" not in plus_details.anonymous

    monkeypatch.setattr(
        requests, "get", lambda *a, **kw: make_response(res_proxy_response())
    )
    max_details = HandlerMax("mytesttoken", cache=shared_cache).getDetails(RES_PROXY_IP)
    assert max_details.anonymous["is_res_proxy"] is True
    assert max_details.anonymous["last_seen"] == "2026-08-21"
    assert max_details.anonymous["percent_days_seen"] == 100


#############
# BOGON TESTS
#############


def test_bogon_details():
    token = "mytesttoken"
    handler = HandlerMax(token)
    details = handler.getDetails("127.0.0.1")
    assert isinstance(details, Details)
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}


#############
# BATCH TESTS
#############


def test_get_batch_details(monkeypatch):
    calls = []

    def mock_post(url, **kwargs):
        calls.append({"url": url, "json": kwargs["json"]})
        return make_response(
            {
                RES_PROXY_IP: res_proxy_response(),
                NON_RES_PROXY_IP: non_res_proxy_response(),
            }
        )

    monkeypatch.setattr(requests, "post", mock_post)
    handler = HandlerMax("mytesttoken")
    results = handler.getBatchDetails([RES_PROXY_IP, NON_RES_PROXY_IP, "127.0.0.1"])

    # bogons are resolved locally and never sent to the API
    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.ipinfo.io/batch"
    assert calls[0]["json"] == [RES_PROXY_IP, NON_RES_PROXY_IP]

    assert len(results) == 3
    res_proxy = results[RES_PROXY_IP]
    assert res_proxy.anonymous["is_res_proxy"] is True
    assert res_proxy.anonymous["last_seen"] == "2026-08-21"
    assert res_proxy.anonymous["percent_days_seen"] == 100
    assert res_proxy.geo["country_name"] == "Tanzania"

    non_res_proxy = results[NON_RES_PROXY_IP]
    assert non_res_proxy.anonymous["is_res_proxy"] is False
    assert "last_seen" not in non_res_proxy.anonymous
    assert "percent_days_seen" not in non_res_proxy.anonymous

    assert results["127.0.0.1"].all == {"bogon": True, "ip": "127.0.0.1"}

    # results are cached under the Max namespace and served from there
    assert handler_utils.cache_key(f"max:{RES_PROXY_IP}") in handler.cache
    assert handler_utils.cache_key(f"max:{NON_RES_PROXY_IP}") in handler.cache
    handler.getBatchDetails([RES_PROXY_IP, NON_RES_PROXY_IP])
    assert len(calls) == 1
