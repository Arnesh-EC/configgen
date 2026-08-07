"""Tests for NetworkConfig's static/DHCP contract.

The DHCP path had never been exercised on the ISO path before the bulk work —
PQC-Playground hardcodes static — so these tests are the first real coverage of
half this class.
"""

import pytest

from configgen import NetworkConfig
from configgen.models import LINUX_BACKENDS, MODES
from configgen.validators import ValidationError

STATIC = dict(mode="static", ip="10.20.0.5", prefix=24, gateway="10.20.0.1", dns1="10.20.0.2")


def _code(**kwargs) -> str:
    with pytest.raises(ValidationError) as exc:
        NetworkConfig(**kwargs)
    return exc.value.code


def test_modes_and_backends_are_the_documented_sets():
    assert MODES == ("static", "dhcp")
    assert LINUX_BACKENDS == ("systemd-networkd", "netplan", "networkmanager")


# --------------------------------------------------------------------------- #
# Static                                                                      #
# --------------------------------------------------------------------------- #
def test_static_minimal():
    cfg = NetworkConfig(**STATIC)
    assert (cfg.mode, cfg.ip, cfg.prefix, cfg.gateway) == ("static", "10.20.0.5", 24, "10.20.0.1")
    assert cfg.dns2 is cfg.dns_suffix is cfg.interface is cfg.mac is None


def test_static_full():
    cfg = NetworkConfig(**STATIC, dns2="10.20.0.3", dns_suffix="ec.lab", interface="ens192")
    assert cfg.dns2 == "10.20.0.3"
    assert cfg.interface == "ens192"


@pytest.mark.parametrize("missing", ["ip", "prefix", "gateway", "dns1"])
def test_static_requires_each_field(missing):
    kwargs = {k: v for k, v in STATIC.items() if k != missing}
    assert _code(**kwargs) == "field_required_in_static"


def test_static_missing_field_is_named():
    kwargs = {k: v for k, v in STATIC.items() if k != "gateway"}
    with pytest.raises(ValidationError) as exc:
        NetworkConfig(**kwargs)
    assert exc.value.field == "gateway"
    assert "gateway" in str(exc.value)


def test_prefix_is_normalised_to_int():
    cfg = NetworkConfig(**{**STATIC, "prefix": "24"})
    assert cfg.prefix == 24 and isinstance(cfg.prefix, int)


# --------------------------------------------------------------------------- #
# DHCP                                                                        #
# --------------------------------------------------------------------------- #
def test_dhcp_bare():
    cfg = NetworkConfig(mode="dhcp")
    assert cfg.mode == "dhcp"
    assert cfg.ip is cfg.prefix is cfg.gateway is None


def test_dhcp_allows_dns_overrides():
    cfg = NetworkConfig(mode="dhcp", dns1="1.1.1.1", dns2="8.8.8.8", dns_suffix="ec.lab")
    assert (cfg.dns1, cfg.dns2, cfg.dns_suffix) == ("1.1.1.1", "8.8.8.8", "ec.lab")


@pytest.mark.parametrize(
    "kwargs", [dict(ip="10.20.0.5"), dict(prefix=24), dict(gateway="10.20.0.1")]
)
def test_dhcp_rejects_static_fields(kwargs):
    assert _code(mode="dhcp", **kwargs) == "field_not_allowed_in_dhcp"


def test_dhcp_rejects_dns2_without_dns1():
    assert _code(mode="dhcp", dns2="8.8.8.8") == "dns2_requires_dns1"


# --------------------------------------------------------------------------- #
# Field formats                                                               #
# --------------------------------------------------------------------------- #
def test_unknown_mode():
    assert _code(mode="bootp") == "invalid_mode"


@pytest.mark.parametrize("field", ["ip", "gateway", "dns1"])
def test_bad_ipv4_is_attributed_to_its_field(field):
    kwargs = {**STATIC, field: "999.1.1.1"}
    with pytest.raises(ValidationError) as exc:
        NetworkConfig(**kwargs)
    assert exc.value.code == "invalid_ipv4"
    assert exc.value.field == field


def test_bad_dns2_is_attributed():
    with pytest.raises(ValidationError) as exc:
        NetworkConfig(**STATIC, dns2="not-an-ip")
    assert (exc.value.code, exc.value.field) == ("invalid_ipv4", "dns2")


def test_bad_prefix_rejected():
    assert _code(**{**STATIC, "prefix": 33}) == "prefix_out_of_range"


def test_bad_interface_rejected():
    assert _code(**STATIC, interface="eth 0") == "interface_invalid"


def test_mac_is_normalised():
    cfg = NetworkConfig(**STATIC, mac="00-50-56-AA-BB-CC")
    assert cfg.mac == "00:50:56:aa:bb:cc"


def test_bad_mac_rejected():
    assert _code(**STATIC, mac="00:50:56") == "invalid_mac"


def test_dns_suffix_is_not_ip_validated():
    """dns_suffix is a DNS name, not an address — it must not go through the IPv4
    validator."""
    cfg = NetworkConfig(mode="dhcp", dns_suffix="corp.ec.lab")
    assert cfg.dns_suffix == "corp.ec.lab"
