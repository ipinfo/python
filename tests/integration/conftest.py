import os

import pytest


@pytest.fixture(autouse=True)
def token():
    """
    The IPinfo API token from `IPINFO_TOKEN`.

    Every test in this package calls the live API, so each one is skipped when
    the variable is missing or empty. CI runs for forks and Dependabot don't
    get the secret, and the workflow sets the variable to an empty string.
    """
    value = os.environ.get("IPINFO_TOKEN")
    if not value:
        pytest.skip("IPINFO_TOKEN is not set")
    return value
