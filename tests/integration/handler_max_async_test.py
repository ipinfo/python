import re

import pytest

from ipinfo import handler_utils
from ipinfo.details import Details
from ipinfo.handler_max_async import AsyncHandlerMax

# Residential proxy example IP from https://ipinfo.io/developers/max-api.
# Residential proxy status is based on a rolling 7-day window, so the tests
# below don't assume it is still flagged; they check the fields are consistent.
RES_PROXY_IP = "102.214.45.113"


def assert_res_proxy_fields(details):
    """Check the Max-only residential proxy fields are present and coherent."""
    anonymous = details.anonymous
    assert isinstance(anonymous["is_res_proxy"], bool)
    if anonymous["is_res_proxy"]:
        assert details.is_anonymous is True
        assert "last_seen" in anonymous
        assert "percent_days_seen" in anonymous
    # last_seen can also be returned when the IP is not a residential proxy
    if "last_seen" in anonymous:
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", anonymous["last_seen"])
    if "percent_days_seen" in anonymous:
        assert isinstance(anonymous["percent_days_seen"], int)
        assert 0 <= anonymous["percent_days_seen"] <= 100


@pytest.mark.asyncio
async def test_get_details(token):
    """Test basic Max API lookup"""
    handler = AsyncHandlerMax(token)
    details = await handler.getDetails("8.8.8.8")

    # Should return Details object
    assert isinstance(details, Details)
    assert details.ip == "8.8.8.8"
    assert hasattr(details, "hostname")

    # Check nested geo object with all fields
    assert hasattr(details, "geo")
    assert isinstance(details.geo, dict)
    assert "city" in details.geo
    assert "region" in details.geo
    assert "region_code" in details.geo
    assert "country" in details.geo
    assert "country_code" in details.geo
    assert "continent" in details.geo
    assert "continent_code" in details.geo
    assert "latitude" in details.geo
    assert "longitude" in details.geo
    assert "timezone" in details.geo
    assert "postal_code" in details.geo
    assert "dma_code" in details.geo
    assert "geoname_id" in details.geo
    assert "radius" in details.geo

    # Check nested as object with all fields
    assert "as" in details.all
    as_obj = details.all["as"]
    assert isinstance(as_obj, dict)
    assert "asn" in as_obj
    assert "name" in as_obj
    assert "domain" in as_obj
    assert "type" in as_obj
    assert "last_changed" in as_obj

    # Check mobile and anonymous objects
    assert hasattr(details, "mobile")
    assert isinstance(details.mobile, dict)
    assert hasattr(details, "anonymous")
    assert isinstance(details.anonymous, dict)
    assert "is_proxy" in details.anonymous
    assert "is_relay" in details.anonymous
    assert "is_tor" in details.anonymous
    assert "is_vpn" in details.anonymous

    # Check Max residential proxy fields; 8.8.8.8 is not a residential proxy
    assert details.anonymous["is_res_proxy"] is False
    assert "last_seen" not in details.anonymous
    assert "percent_days_seen" not in details.anonymous

    # Check all network/type flags
    assert hasattr(details, "is_anonymous")
    assert hasattr(details, "is_anycast")
    assert hasattr(details, "is_hosting")
    assert hasattr(details, "is_mobile")
    assert hasattr(details, "is_satellite")

    # Check geo formatting was applied
    assert "country_name" in details.geo
    assert "isEU" in details.geo
    assert "country_flag_url" in details.geo

    await handler.deinit()


@pytest.mark.asyncio
async def test_get_details_res_proxy(token):
    """Test Max API lookup of a known residential proxy IP"""
    handler = AsyncHandlerMax(token)
    details = await handler.getDetails(RES_PROXY_IP)

    assert isinstance(details, Details)
    assert details.ip == RES_PROXY_IP
    assert_res_proxy_fields(details)

    await handler.deinit()


#####################
# BATCH TESTS
#####################


@pytest.mark.asyncio
async def test_batch_ips(token):
    """Test batch request with IPs"""
    handler = AsyncHandlerMax(token)
    results = await handler.getBatchDetails(["8.8.8.8", "1.1.1.1"])

    assert len(results) == 2
    assert "8.8.8.8" in results
    assert "1.1.1.1" in results

    # Both should be Details objects
    assert isinstance(results["8.8.8.8"], Details)
    assert isinstance(results["1.1.1.1"], Details)

    # Check structure - Max API returns nested geo and as objects
    assert hasattr(results["8.8.8.8"], "geo")
    assert "as" in results["8.8.8.8"].all

    await handler.deinit()


@pytest.mark.asyncio
async def test_batch_res_proxy(token):
    """Test batch request includes the residential proxy fields"""
    handler = AsyncHandlerMax(token)
    results = await handler.getBatchDetails(["8.8.8.8", RES_PROXY_IP])

    assert len(results) == 2
    assert_res_proxy_fields(results["8.8.8.8"])
    assert_res_proxy_fields(results[RES_PROXY_IP])

    await handler.deinit()


@pytest.mark.asyncio
async def test_batch_with_bogon(token):
    """Test batch including bogon IPs"""
    handler = AsyncHandlerMax(token)
    results = await handler.getBatchDetails(
        [
            "8.8.8.8",
            "127.0.0.1",  # Bogon
            "1.1.1.1",
        ]
    )

    assert len(results) == 3

    # Normal IPs should be Details
    assert isinstance(results["8.8.8.8"], Details)
    assert isinstance(results["1.1.1.1"], Details)

    # Bogon should also be Details with bogon flag
    assert isinstance(results["127.0.0.1"], Details)
    assert results["127.0.0.1"].bogon == True

    await handler.deinit()


#####################
# CACHING TESTS
#####################


@pytest.mark.asyncio
async def test_caching(token):
    """Test that results are properly cached"""
    handler = AsyncHandlerMax(token)

    # First request - should hit API
    details1 = await handler.getDetails("8.8.8.8")
    assert isinstance(details1, Details)

    # Second request - should come from cache
    details2 = await handler.getDetails("8.8.8.8")
    assert isinstance(details2, Details)
    assert details2.ip == details1.ip

    # Verify cache key exists, namespaced so it can't collide with Plus
    cache_key_val = handler_utils.cache_key("max:8.8.8.8")
    assert cache_key_val in handler.cache
    assert handler_utils.cache_key("8.8.8.8") not in handler.cache

    await handler.deinit()


@pytest.mark.asyncio
async def test_batch_caching(token):
    """Test that batch results are properly cached"""
    handler = AsyncHandlerMax(token)

    # First batch request
    results1 = await handler.getBatchDetails(["8.8.8.8", "1.1.1.1"])
    assert len(results1) == 2

    # Second batch with same IPs (should come from cache)
    results2 = await handler.getBatchDetails(["8.8.8.8", "1.1.1.1"])
    assert len(results2) == 2
    assert results2["8.8.8.8"].ip == results1["8.8.8.8"].ip

    await handler.deinit()
