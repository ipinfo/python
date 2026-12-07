import pytest

from ipinfo import handler_utils
from ipinfo.cache.default import DefaultCache
from ipinfo.details import Details
from ipinfo.handler_plus_async import AsyncHandlerPlus


@pytest.mark.asyncio
async def test_init():
    token = "mytesttoken"
    handler = AsyncHandlerPlus(token)
    assert handler.access_token == token
    assert isinstance(handler.cache, DefaultCache)
    assert "US" in handler.countries
    await handler.deinit()


@pytest.mark.asyncio
async def test_headers():
    token = "mytesttoken"
    handler = AsyncHandlerPlus(token, headers={"custom_field": "yes"})
    headers = handler_utils.get_headers(token, handler.headers)
    await handler.deinit()

    assert "user-agent" in headers
    assert "accept" in headers
    assert "authorization" in headers
    assert "custom_field" in headers


#############
# BOGON TESTS
#############


@pytest.mark.asyncio
async def test_bogon_details():
    token = "mytesttoken"
    handler = AsyncHandlerPlus(token)
    details = await handler.getDetails("127.0.0.1")
    assert isinstance(details, Details)
    assert details.all == {"bogon": True, "ip": "127.0.0.1"}
    await handler.deinit()
