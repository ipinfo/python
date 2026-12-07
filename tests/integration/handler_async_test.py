import sys

import pytest

import ipinfo
from ipinfo.details import Details
from ipinfo.handler_async import AsyncHandler

skip_if_python_3_11_or_later = sys.version_info >= (3, 11)


@pytest.mark.asyncio
async def test_get_details(token):
    handler = AsyncHandler(token)
    details = await handler.getDetails("8.8.8.8")
    assert isinstance(details, Details)
    assert details.ip == "8.8.8.8"
    assert details.hostname == "dns.google"
    assert details.city == "Mountain View"
    assert details.region == "California"
    assert details.country == "US"
    assert details.country_name == "United States"
    assert details.isEU == False
    country_flag = details.country_flag
    assert country_flag["emoji"] == "🇺🇸"
    assert country_flag["unicode"] == "U+1F1FA U+1F1F8"
    country_flag_url = details.country_flag_url
    assert (
        country_flag_url == "https://cdn.ipinfo.io/static/images/countries-flags/US.svg"
    )
    country_currency = details.country_currency
    assert country_currency["code"] == "USD"
    assert country_currency["symbol"] == "$"
    continent = details.continent
    assert continent["code"] == "NA"
    assert continent["name"] == "North America"
    assert details.loc is not None
    assert details.latitude is not None
    assert details.longitude is not None
    assert details.postal == "94043"
    assert details.timezone == "America/Los_Angeles"

    asn = details.asn
    assert asn["asn"] == "AS15169"
    assert asn["name"] == "Google LLC"
    assert asn["domain"] == "google.com"
    assert asn["route"] == "8.8.8.0/24"
    assert asn["type"] == "hosting"

    company = details.company
    assert company["name"] == "Google LLC"
    assert company["domain"] == "google.com"
    assert company["type"] == "hosting"

    privacy = details.privacy
    assert privacy["vpn"] == False
    assert privacy["proxy"] == False
    assert privacy["tor"] == False
    assert privacy["relay"] == False
    assert privacy["hosting"] == True
    assert privacy["service"] == ""

    abuse = details.abuse
    assert abuse["address"] == "US, CA, Mountain View, 1600 Amphitheatre Parkway, 94043"
    assert abuse["country"] == "US"
    assert abuse["email"] == "network-abuse@google.com"
    assert abuse["name"] == "Abuse"
    assert abuse["network"] == "8.8.8.0/24"
    assert abuse["phone"] == "+1-650-253-0000"

    domains = details.domains
    assert domains["ip"] == "8.8.8.8"
    # NOTE: actual number changes too much
    assert "total" in domains
    assert len(domains["domains"]) == 5

    await handler.deinit()


#############
# BATCH TESTS
#############

_batch_ip_addrs = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]


def _check_batch_details(ips, details):
    """Helper for batch tests."""
    for ip in ips:
        assert ip in details
        d = details[ip]
        assert d["ip"] == ip
        assert "country" in d
        assert "country_name" in d
        assert "asn" in d
        assert "company" in d
        assert "privacy" in d
        assert "abuse" in d
        assert "domains" in d


@pytest.mark.skipif(
    skip_if_python_3_11_or_later, reason="Requires Python 3.10 or earlier"
)
@pytest.mark.parametrize("batch_size", [None, 1, 2, 3])
@pytest.mark.asyncio
async def test_get_batch_details(token, batch_size):
    handler = AsyncHandler(token)
    details = await handler.getBatchDetails(_batch_ip_addrs, batch_size=batch_size)
    _check_batch_details(_batch_ip_addrs, details)
    await handler.deinit()


def _check_iterative_batch_details(ip, details):
    """Helper for iterative batch tests."""
    assert ip == details.get("ip")
    assert "country" in details
    assert "city" in details
    assert "asn" in details or "anycast" in details
    assert "company" in details or "org" in details
    assert "privacy" in details or "anycast" in details
    assert "abuse" in details or "anycast" in details
    assert "domains" in details or "anycast" in details


@pytest.mark.parametrize("batch_size", [None, 1, 2, 3])
@pytest.mark.asyncio
async def test_get_iterative_batch_details(token, batch_size):
    handler = AsyncHandler(token)
    async for ip, details in handler.getBatchDetailsIter(_batch_ip_addrs, batch_size):
        _check_iterative_batch_details(ip, details)


@pytest.mark.skipif(
    skip_if_python_3_11_or_later, reason="Requires Python 3.10 or earlier"
)
@pytest.mark.parametrize("batch_size", [None, 1, 2, 3])
@pytest.mark.asyncio
async def test_get_batch_details_total_timeout(token, batch_size):
    handler = AsyncHandler(token)
    with pytest.raises(ipinfo.exceptions.TimeoutExceededError):
        await handler.getBatchDetails(
            _batch_ip_addrs, batch_size=batch_size, timeout_total=0.001
        )
    await handler.deinit()
