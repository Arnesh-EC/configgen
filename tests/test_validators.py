"""Tests for every validator, including the field/code annotations.

Each validator is checked for what it accepts, what it rejects, and — because
bulk callers report failures per row and column — that it labels the rejection
with a stable ``field`` and ``code``.
"""

import pytest

from configgen.validators import (
    ValidationError,
    validate_hostname_rfc,
    validate_interface,
    validate_ipv4,
    validate_mac,
    validate_netbios_name,
    validate_password,
    validate_prefix,
    validate_username,
)


def _code(fn, *args, **kwargs) -> str:
    with pytest.raises(ValidationError) as exc:
        fn(*args, **kwargs)
    return exc.value.code


# --------------------------------------------------------------------------- #
# ValidationError itself                                                      #
# --------------------------------------------------------------------------- #
def test_validation_error_is_a_value_error():
    """Existing callers catch ValueError; that must keep working."""
    assert issubclass(ValidationError, ValueError)


def test_validation_error_message_is_unchanged_by_annotations():
    plain = ValidationError("boom")
    annotated = ValidationError("boom", field="gateway", code="invalid_ipv4")
    assert str(plain) == str(annotated) == "boom"
    assert (plain.field, plain.code) == (None, None)
    assert (annotated.field, annotated.code) == ("gateway", "invalid_ipv4")


# --------------------------------------------------------------------------- #
# Hostname                                                                    #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "value",
    ["a", "web01", "web-01", "web01.ec.lab", "0abc", "x" * 63, ".".join(["ab"] * 80)],
)
def test_hostname_accepts(value):
    assert validate_hostname_rfc(value) == value


@pytest.mark.parametrize(
    "value,code",
    [
        ("x" * 254, "hostname_too_long"),
        ("web..lab", "hostname_empty_label"),
        ("", "hostname_empty_label"),
        ("x" * 64, "hostname_label_too_long"),
        ("-web", "hostname_invalid_label"),
        ("web-", "hostname_invalid_label"),
        ("web_01", "hostname_invalid_label"),
        ("web 01", "hostname_invalid_label"),
        ("web$01", "hostname_invalid_label"),
    ],
)
def test_hostname_rejects(value, code):
    assert _code(validate_hostname_rfc, value) == code


def test_hostname_error_carries_field():
    with pytest.raises(ValidationError) as exc:
        validate_hostname_rfc("web_01")
    assert exc.value.field == "hostname"


# --------------------------------------------------------------------------- #
# NetBIOS                                                                     #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", ["WEB01", "web-01", "A", "x" * 15, "A1_b.c"])
def test_netbios_accepts(value):
    assert validate_netbios_name(value) == value


@pytest.mark.parametrize(
    "value,code",
    [
        ("", "netbios_empty"),
        ("x" * 16, "netbios_too_long"),
        ("web 01", "netbios_invalid"),
        ("web\\01", "netbios_invalid"),
        ("-web", "netbios_invalid"),
        ("web-", "netbios_invalid"),
        ("12345", "netbios_all_numeric"),
    ],
)
def test_netbios_rejects(value, code):
    assert _code(validate_netbios_name, value) == code


# --------------------------------------------------------------------------- #
# IPv4                                                                        #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", ["0.0.0.0", "10.20.0.5", "255.255.255.255"])
def test_ipv4_accepts(value):
    assert validate_ipv4(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "192.168.001.001",  # ambiguous leading zeros
        "10.20.0",
        "10.20.0.256",
        "10.20.0.5/24",
        "::1",
        "",
        "not-an-ip",
        " 10.20.0.5",
    ],
)
def test_ipv4_rejects(value):
    assert _code(validate_ipv4, value) == "invalid_ipv4"


def test_ipv4_field_is_caller_supplied():
    with pytest.raises(ValidationError) as exc:
        validate_ipv4("nope", field="gateway")
    assert exc.value.field == "gateway"


# --------------------------------------------------------------------------- #
# Prefix                                                                      #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value,expected", [(1, 1), (24, 24), ("24", 24), (32, 32)])
def test_prefix_accepts_and_normalises(value, expected):
    result = validate_prefix(value)
    assert result == expected
    assert isinstance(result, int)


@pytest.mark.parametrize(
    "value,code",
    [
        (0, "prefix_out_of_range"),
        (33, "prefix_out_of_range"),
        (-1, "prefix_out_of_range"),
        ("abc", "prefix_not_an_integer"),
        (None, "prefix_not_an_integer"),
    ],
)
def test_prefix_rejects(value, code):
    assert _code(validate_prefix, value) == code


def test_prefix_truncates_floats():
    """Pinning existing behaviour rather than asserting a rejection that does not
    happen: int() truncates, so 24.9 is accepted as 24."""
    assert validate_prefix(24.9) == 24


# --------------------------------------------------------------------------- #
# Username / password                                                         #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", ["root", "Administrator", "_svc", "a.b-c_d", "x" * 32])
def test_username_accepts(value):
    assert validate_username(value) == value


@pytest.mark.parametrize(
    "value,code",
    [
        ("", "username_empty"),
        ("x" * 33, "username_too_long"),
        ("1abc", "username_invalid"),
        ("a b", "username_invalid"),
        ("a;b", "username_invalid"),
        ("a$b", "username_invalid"),
    ],
)
def test_username_rejects(value, code):
    assert _code(validate_username, value) == code


@pytest.mark.parametrize("value", ["p", "S3cr3t!", "with space", "with'quote", "’smart"])
def test_password_accepts(value):
    assert validate_password(value) == value


@pytest.mark.parametrize(
    "value,code",
    [
        ("", "password_empty"),
        ("a\nb", "password_forbidden_character"),
        ("a\rb", "password_forbidden_character"),
        ("a\x00b", "password_forbidden_character"),
    ],
)
def test_password_rejects(value, code):
    assert _code(validate_password, value) == code


# --------------------------------------------------------------------------- #
# Interface / MAC                                                             #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", ["eth0", "ens192", "Ethernet0", "br-lan", "eno1.100"])
def test_interface_accepts(value):
    assert validate_interface(value) == value


@pytest.mark.parametrize(
    "value,code",
    [
        ("", "interface_empty"),
        ("x" * 16, "interface_invalid"),
        ("-eth0", "interface_invalid"),
        ("eth 0", "interface_invalid"),
        ("eth/0", "interface_invalid"),
    ],
)
def test_interface_rejects(value, code):
    assert _code(validate_interface, value) == code


@pytest.mark.parametrize(
    "value,expected",
    [
        ("00:50:56:aa:bb:cc", "00:50:56:aa:bb:cc"),
        ("00:50:56:AA:BB:CC", "00:50:56:aa:bb:cc"),
        ("00-50-56-AA-BB-CC", "00:50:56:aa:bb:cc"),
    ],
)
def test_mac_accepts_and_normalises(value, expected):
    """Windows reports hyphen-separated upper case, ESXi and Linux colon-separated
    lower case; both must land on one canonical form."""
    assert validate_mac(value) == expected


@pytest.mark.parametrize(
    "value", ["", "00:50:56:aa:bb", "00:50:56:aa:bb:cc:dd", "0050.56aa.bbcc", "zz:50:56:aa:bb:cc"]
)
def test_mac_rejects(value):
    assert _code(validate_mac, value) == "invalid_mac"
