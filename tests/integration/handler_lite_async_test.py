import pytest

from ipinfo.details import Details
from ipinfo.handler_lite_async import AsyncHandlerLite


@pytest.mark.asyncio
async def test_get_details(token):
    handler = AsyncHandlerLite(token)
    details = await handler.getDetails("8.8.8.8")
    assert isinstance(details, Details)
    assert details.ip == "8.8.8.8"
    assert details.asn == "AS15169"
    assert details.as_name == "Google LLC"
    assert details.as_domain == "google.com"
    assert details.country_code == "US"
    assert details.country == "United States"
    assert details.continent_code == "NA"
    assert details.continent == {"code": "NA", "name": "North America"}
    assert details.country_name == "United States"
    assert not details.isEU
    assert (
        details.country_flag_url
        == "https://cdn.ipinfo.io/static/images/countries-flags/US.svg"
    )
    assert details.country_flag == {"emoji": "🇺🇸", "unicode": "U+1F1FA U+1F1F8"}
    assert details.country_currency == {"code": "USD", "symbol": "$"}
    assert not hasattr(details, "latitude")
    assert not hasattr(details, "longitude")

    await handler.deinit()
