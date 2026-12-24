import json

import pytest

from ipinfo import handler_utils
from ipinfo.cache.default import DefaultCache
from ipinfo.details import Details
from ipinfo.error import APIError
from ipinfo.exceptions import RequestQuotaExceededError
from ipinfo.handler_max_async import AsyncHandlerMax
from ipinfo.handler_plus_async import AsyncHandlerPlus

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


class MockResponse:
    def __init__(self, text, status, headers):
        self._text = text
        self.status = status
        self.headers = headers

    async def text(self):
        return self._text

    async def json(self):
        return json.loads(self._text)

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    async def __aenter__(self):
        return self

    async def release(self):
        pass

    def raise_for_status(self):
        if self.status >= 400:
            raise Exception(f"HTTP {self.status}")


def json_response(payload, status=200):
    return MockResponse(
        json.dumps(payload), status, {"Content-Type": "application/json"}
    )


def mock_handler_get(monkeypatch, handler, response_factory):
    """Patch the handler's session so each GET returns `response_factory()`."""
    calls = []

    def mock_get(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return response_factory()

    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "get", mock_get)
    return calls


@pytest.mark.asyncio
async def test_init():
    token = "mytesttoken"
    handler = AsyncHandlerMax(token)
    assert handler.access_token == token
    assert isinstance(handler.cache, DefaultCache)
    assert "US" in handler.countries
    await handler.deinit()


@pytest.mark.asyncio
async def test_init_creates_session():
    handler = AsyncHandlerMax("mytesttoken")
    await handler.init()
    assert handler.httpsess is not None
    await handler.deinit()
    assert handler.httpsess is None


@pytest.mark.asyncio
async def test_headers():
    token = "mytesttoken"
    handler = AsyncHandlerMax(token, headers={"custom_field": "yes"})
    headers = handler_utils.get_headers(token, handler.headers)
    await handler.deinit()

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
@pytest.mark.asyncio
async def test_get_details_request(monkeypatch, ip_address, expected_url):
    handler = AsyncHandlerMax("mytesttoken", headers={"custom_field": "yes"})
    calls = mock_handler_get(
        monkeypatch, handler, lambda: json_response(non_res_proxy_response())
    )
    await handler.getDetails(ip_address)

    assert len(calls) == 1
    assert calls[0]["url"] == expected_url
    assert calls[0]["headers"]["authorization"] == "Bearer mytesttoken"
    assert calls[0]["headers"]["custom_field"] == "yes"
    await handler.deinit()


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
            "Service Unavailable",
            {"error": "Service Unavailable"},
            id="5xx_not_json",
        ),
        pytest.param(
            403,
            {"Content-Type": "application/json"},
            '{"message": "missing token"}',
            {"message": "missing token"},
            id="4xx_json",
        ),
        pytest.param(
            400,
            {"Content-Type": "application/json"},
            '{"message": "missing field"}',
            {"message": "missing field"},
            id="400",
        ),
    ],
)
@pytest.mark.asyncio
async def test_get_details_error(
    monkeypatch,
    mock_resp_status_code,
    mock_resp_headers,
    mock_resp_error_msg,
    expected_error_json,
):
    handler = AsyncHandlerMax("mytesttoken")
    mock_handler_get(
        monkeypatch,
        handler,
        lambda: MockResponse(
            mock_resp_error_msg, mock_resp_status_code, mock_resp_headers
        ),
    )
    with pytest.raises(APIError) as exc_info:
        await handler.getDetails(NON_RES_PROXY_IP)
    assert exc_info.value.error_code == mock_resp_status_code
    assert exc_info.value.error_json == expected_error_json
    await handler.deinit()


@pytest.mark.asyncio
async def test_get_details_quota_error(monkeypatch):
    handler = AsyncHandlerMax("mytesttoken")
    mock_handler_get(
        monkeypatch, handler, lambda: MockResponse("Quota exceeded", 429, {})
    )
    with pytest.raises(RequestQuotaExceededError):
        await handler.getDetails(NON_RES_PROXY_IP)
    await handler.deinit()


######################
# RESIDENTIAL PROXY
######################


@pytest.mark.asyncio
async def test_get_details_res_proxy(monkeypatch):
    handler = AsyncHandlerMax("mytesttoken")
    mock_handler_get(monkeypatch, handler, lambda: json_response(res_proxy_response()))
    details = await handler.getDetails(RES_PROXY_IP)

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
    await handler.deinit()


@pytest.mark.asyncio
async def test_get_details_not_res_proxy(monkeypatch):
    handler = AsyncHandlerMax("mytesttoken")
    mock_handler_get(
        monkeypatch, handler, lambda: json_response(non_res_proxy_response())
    )
    details = await handler.getDetails(NON_RES_PROXY_IP)

    assert isinstance(details, Details)
    assert details.ip == NON_RES_PROXY_IP
    assert details.is_anonymous is False
    assert details.anonymous["is_res_proxy"] is False
    assert "last_seen" not in details.anonymous
    assert "percent_days_seen" not in details.anonymous
    assert details.geo["country_name"] == "United States"
    await handler.deinit()


#############
# CACHING
#############


@pytest.mark.asyncio
async def test_cache_key_is_namespaced(monkeypatch):
    handler = AsyncHandlerMax("mytesttoken")
    calls = mock_handler_get(
        monkeypatch, handler, lambda: json_response(res_proxy_response())
    )
    details1 = await handler.getDetails(RES_PROXY_IP)
    details2 = await handler.getDetails(RES_PROXY_IP)

    assert len(calls) == 1
    assert details2.anonymous == details1.anonymous
    assert handler_utils.cache_key(f"max:{RES_PROXY_IP}") in handler.cache
    assert handler_utils.cache_key(RES_PROXY_IP) not in handler.cache
    await handler.deinit()


@pytest.mark.asyncio
async def test_shared_cache_does_not_return_plus_data(monkeypatch):
    plus_response = res_proxy_response()
    del plus_response["anonymous"]["is_res_proxy"]
    del plus_response["anonymous"]["last_seen"]
    del plus_response["anonymous"]["percent_days_seen"]

    shared_cache = DefaultCache(maxsize=16, ttl=60)

    plus_handler = AsyncHandlerPlus("mytesttoken", cache=shared_cache)
    mock_handler_get(monkeypatch, plus_handler, lambda: json_response(plus_response))
    plus_details = await plus_handler.getDetails(RES_PROXY_IP)
    assert "is_res_proxy" not in plus_details.anonymous
    await plus_handler.deinit()

    max_handler = AsyncHandlerMax("mytesttoken", cache=shared_cache)
    mock_handler_get(
        monkeypatch, max_handler, lambda: json_response(res_proxy_response())
    )
    max_details = await max_handler.getDetails(RES_PROXY_IP)
    assert max_details.anonymous["is_res_proxy"] is True
    assert max_details.anonymous["last_seen"] == "2026-08-21"
    assert max_details.anonymous["percent_days_seen"] == 100
    await max_handler.deinit()


#############
# BOGON TESTS
#############


@pytest.mark.asyncio
async def test_bogon_details():
    token = "mytesttoken"
    handler = AsyncHandlerMax(token)
    details = await handler.getDetails("127.0.0.1")
    assert isinstance(details, Details)
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}
    await handler.deinit()


#############
# BATCH TESTS
#############


@pytest.mark.asyncio
async def test_get_batch_details(monkeypatch):
    calls = []

    async def mock_post(url, **kwargs):
        calls.append({"url": url, "data": json.loads(kwargs["data"])})
        return json_response(
            {
                RES_PROXY_IP: res_proxy_response(),
                NON_RES_PROXY_IP: non_res_proxy_response(),
            }
        )

    handler = AsyncHandlerMax("mytesttoken")
    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "post", mock_post)
    results = await handler.getBatchDetails(
        [RES_PROXY_IP, NON_RES_PROXY_IP, "127.0.0.1"]
    )

    # bogons are resolved locally and never sent to the API
    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.ipinfo.io/batch"
    assert calls[0]["data"] == [RES_PROXY_IP, NON_RES_PROXY_IP]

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
    await handler.getBatchDetails([RES_PROXY_IP, NON_RES_PROXY_IP])
    assert len(calls) == 1
    await handler.deinit()
