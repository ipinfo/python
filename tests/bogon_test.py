from ipaddress import IPv4Network, IPv6Address

import pytest

from ipinfo.bogon import BOGON_NETWORKS, is_bogon

IPV4_BOGONS = [
    network for network in BOGON_NETWORKS if isinstance(network, IPv4Network)
]


@pytest.mark.parametrize("network", IPV4_BOGONS, ids=str)
def test_6to4_and_teredo_forms_of_ipv4_bogons_are_bogons(network):
    ipv4 = int(network.network_address)
    # 6to4 (2002::/16) embeds the address in bits 16-47, Teredo
    # (2001::/32) puts the server address in bits 32-63.
    six_to_four = IPv6Address((0x2002 << 112) | (ipv4 << 80))
    teredo = IPv6Address((0x20010000 << 96) | (ipv4 << 64))

    assert is_bogon(str(six_to_four))
    assert is_bogon(str(teredo))
