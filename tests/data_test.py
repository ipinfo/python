import pytest

from ipinfo.data import countries_currencies

# Members of the euro area as of 2026.
EURO_AREA = [
    "AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR",
    "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT", "SI", "SK",
]  # fmt: skip


@pytest.mark.parametrize("country", EURO_AREA)
def test_euro_area_countries_use_the_euro(country):
    assert countries_currencies[country] == {"code": "EUR", "symbol": "€"}
