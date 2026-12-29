import json
from unittest.mock import Mock

import aiohttp
import pytest

from ipinfo import handler_utils
from ipinfo.cache.default import DefaultCache
from ipinfo.details import Details
from ipinfo.error import APIError
from ipinfo.exceptions import RequestQuotaExceededError
from ipinfo.handler_async import AsyncHandler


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


@pytest.mark.asyncio
async def test_init():
    token = "mytesttoken"
    handler = AsyncHandler(token)
    assert handler.access_token == token
    assert isinstance(handler.cache, DefaultCache)
    assert "PK" in handler.countries
    await handler.deinit()


@pytest.mark.asyncio
async def test_headers():
    token = "mytesttoken"
    handler = AsyncHandler(token, headers={"custom_field": "yes"})
    headers = handler_utils.get_headers(token, handler.headers)
    await handler.deinit()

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
    async def mock_get(*args, **kwargs):
        response = MockResponse(
            status=mock_resp_status_code,
            text=mock_resp_error_msg,
            headers=mock_resp_headers,
        )
        return response

    monkeypatch.setattr(
        aiohttp.ClientSession,
        "get",
        lambda *args, **kwargs: aiohttp.client._RequestContextManager(mock_get()),
    )
    token = "mytesttoken"
    handler = AsyncHandler(token)
    with pytest.raises(APIError) as exc_info:
        await handler.getDetails("8.8.8.8")
    assert exc_info.value.error_code == mock_resp_status_code
    assert exc_info.value.error_json == expected_error_json


@pytest.mark.asyncio
async def test_get_details_quota_error(monkeypatch):
    async def mock_get(*args, **kwargs):
        response = MockResponse(status=429, text="Quota exceeded", headers={})
        return response

    monkeypatch.setattr(
        aiohttp.ClientSession,
        "get",
        lambda *args, **kwargs: aiohttp.client._RequestContextManager(mock_get()),
    )
    token = "mytesttoken"
    handler = AsyncHandler(token)
    with pytest.raises(RequestQuotaExceededError):
        await handler.getDetails("8.8.8.8")


#############
# BOGON TESTS
#############


@pytest.mark.asyncio
async def test_bogon_details():
    token = "mytesttoken"
    handler = AsyncHandler(token)
    details = await handler.getDetails("127.0.0.1")
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}


#################
# RESPROXY TESTS
#################


@pytest.mark.asyncio
async def test_get_resproxy(monkeypatch):
    mock_response = MockResponse(
        json.dumps(
            {
                "ip": "175.107.211.204",
                "last_seen": "2025-01-20",
                "percent_days_seen": 0.85,
                "service": "example_service",
            }
        ),
        200,
        {"Content-Type": "application/json"},
    )

    def mock_get(*args, **kwargs):
        return mock_response

    handler = AsyncHandler("test_token")
    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "get", mock_get)

    details = await handler.getResproxy("175.107.211.204")
    assert isinstance(details, Details)
    assert details.ip == "175.107.211.204"
    assert details.last_seen == "2025-01-20"
    assert details.percent_days_seen == 0.85
    assert details.service == "example_service"
    await handler.deinit()


@pytest.mark.asyncio
async def test_get_resproxy_caching(monkeypatch):
    call_count = 0

    def mock_get(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return MockResponse(
            json.dumps(
                {
                    "ip": "175.107.211.204",
                    "last_seen": "2025-01-20",
                    "percent_days_seen": 0.85,
                    "service": "example_service",
                }
            ),
            200,
            {"Content-Type": "application/json"},
        )

    handler = AsyncHandler("test_token")
    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "get", mock_get)

    # First call should hit the API
    details1 = await handler.getResproxy("175.107.211.204")
    # Second call should hit the cache
    details2 = await handler.getResproxy("175.107.211.204")
    assert details1.ip == details2.ip
    # Verify only one API call was made (second was cached)
    assert call_count == 1
    await handler.deinit()


class MockBatchResponse(MockResponse):
    """MockResponse with raise_for_status for batch endpoint mocking."""

    def raise_for_status(self):
        if self.status >= 400:
            raise Exception(f"HTTP {self.status}")


@pytest.mark.asyncio
async def test_get_batch_details_with_resproxy(monkeypatch):
    """Prefixed lookups like 'resproxy/IP' should not crash in async getBatchDetails."""
    mock_api_response = {
        "resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "example"},
        "8.8.8.8": {"ip": "8.8.8.8", "country": "US"},
    }

    async def mock_post(*args, **kwargs):
        return MockBatchResponse(
            json.dumps(mock_api_response),
            200,
            {"Content-Type": "application/json"},
        )

    handler = AsyncHandler("test_token")
    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "post", mock_post)
    result = await handler.getBatchDetails(["resproxy/1.2.3.4", "8.8.8.8"])
    assert "resproxy/1.2.3.4" in result
    assert "8.8.8.8" in result
    await handler.deinit()


@pytest.mark.asyncio
async def test_get_batch_details_mixed_resproxy_and_bogon(monkeypatch):
    """Async getBatchDetails: mixing prefixed, plain, and bogon IPs."""
    mock_api_response = {
        "resproxy/1.2.3.4": {"ip": "1.2.3.4", "service": "ex"},
        "8.8.8.8": {"ip": "8.8.8.8", "country": "US"},
    }

    async def mock_post(*args, **kwargs):
        return MockBatchResponse(
            json.dumps(mock_api_response),
            200,
            {"Content-Type": "application/json"},
        )

    handler = AsyncHandler("test_token")
    handler._ensure_aiohttp_ready()
    monkeypatch.setattr(handler.httpsess, "post", mock_post)
    result = await handler.getBatchDetails(["resproxy/1.2.3.4", "8.8.8.8", "127.0.0.1"])
    assert "resproxy/1.2.3.4" in result
    assert "8.8.8.8" in result
    await handler.deinit()


class MockIterResponse:
    def __init__(self, ips, status=200):
        self.ips = ips
        self.status = status

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(Mock(), (), status=self.status)

    async def json(self):
        return {ip: {"ip": ip, "country": "US"} for ip in self.ips}


def mock_iter_post(monkeypatch, statuses=()):
    """Answer each batch with the next status, and with 200 once they run out."""
    statuses = iter(statuses)

    async def mock_post(self, url, json=None, **kwargs):
        return MockIterResponse(json, next(statuses, 200))

    monkeypatch.setattr(aiohttp.ClientSession, "post", mock_post)


@pytest.mark.asyncio
async def test_get_batch_details_iter_yields_each_address_once(monkeypatch):
    mock_iter_post(monkeypatch)
    handler = AsyncHandler("test_token")
    ips = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]

    results = [ip async for ip, _ in handler.getBatchDetailsIter(ips, batch_size=1)]

    assert results == ips


@pytest.mark.asyncio
async def test_get_batch_details_iter_cached_and_bogon(monkeypatch):
    mock_iter_post(monkeypatch)
    handler = AsyncHandler("test_token")
    ips = ["127.0.0.1", "1.1.1.1"]

    # nothing is cached on the first pass, everything is on the second
    for _ in range(2):
        results = {
            ip: details async for ip, details in handler.getBatchDetailsIter(ips)
        }
        assert sorted(results) == ["1.1.1.1", "127.0.0.1"]
        assert results["127.0.0.1"].bogon is True
        assert results["1.1.1.1"]["country_name"] == "United States"


@pytest.mark.asyncio
async def test_get_batch_details_iter_empty_input():
    handler = AsyncHandler("test_token")

    assert [item async for item in handler.getBatchDetailsIter([])] == []


@pytest.mark.parametrize(
    ("status", "expected_error"),
    [(500, aiohttp.ClientResponseError), (429, RequestQuotaExceededError)],
)
@pytest.mark.asyncio
async def test_get_batch_details_iter_http_error(monkeypatch, status, expected_error):
    mock_iter_post(monkeypatch, [status])
    handler = AsyncHandler("test_token")

    with pytest.raises(expected_error):
        [item async for item in handler.getBatchDetailsIter(["8.8.8.8"])]


@pytest.mark.parametrize("status", [500, 429])
@pytest.mark.asyncio
async def test_get_batch_details_iter_http_error_without_raise_on_fail(
    monkeypatch, status
):
    """With raise_on_fail off, it yields the batches that succeeded, then stops."""
    mock_iter_post(monkeypatch, [200, status])
    handler = AsyncHandler("test_token")
    ips = ["8.8.8.8", "1.1.1.1", "9.9.9.9"]

    results = [
        ip
        async for ip, _ in handler.getBatchDetailsIter(
            ips, batch_size=1, raise_on_fail=False
        )
    ]

    assert results == ["8.8.8.8"]
