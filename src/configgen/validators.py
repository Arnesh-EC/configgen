"""Input validators for config generation.

These raise `ValidationError` (a `ValueError` subclass) rather than an argparse
type, so they're reusable by any caller — CLI, REST API, or direct library use.
The CLI adapts `ValidationError` into argparse errors. IPv4 validation uses the
stdlib `ipaddress` module; hostname validation uses an RFC 952/1123 regex.
"""

import ipaddress
import re


class ValidationError(ValueError):
    """Raised when a config input fails validation.

    ``field`` and ``code`` are machine-readable annotations for callers that
    render per-row failure tables ("row 17, column `gateway`: invalid_ipv4")
    instead of a human sentence. Both are optional and default to ``None``;
    ``str(exc)`` is exactly the message, unchanged, so existing callers that only
    format the exception see no difference.
    """

    def __init__(
        self, message: str, *, field: str | None = None, code: str | None = None
    ):
        super().__init__(message)
        #: Name of the offending input (e.g. ``"gateway"``), when known.
        self.field = field
        #: Stable machine-readable reason (e.g. ``"invalid_ipv4"``), when known.
        self.code = code


_LABEL_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$")
# Account name: start with a letter or underscore, then letters/digits/._- .
# Permissive enough for both Linux logins (root) and Windows accounts (Administrator).
_USERNAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]*$")
# NetBIOS computer name: ≤15 chars, no reserved punctuation, no leading/trailing
# punctuation.
_NETBIOS_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,13}[A-Za-z0-9])?$")
# Linux network interface name (IFNAMSIZ caps it at 15 bytes plus NUL).
_IFACE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,14}$")
_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


def validate_hostname_rfc(value: str, *, field: str = "hostname") -> str:
    """RFC 952/1123: labels ≤63 chars, total ≤253, alphanumeric+hyphens, no leading/trailing hyphen, no underscore."""
    if len(value) > 253:
        raise ValidationError(
            f"Hostname too long ({len(value)} chars, max 253).",
            field=field,
            code="hostname_too_long",
        )
    for label in value.split("."):
        if not label:
            raise ValidationError(
                f"Hostname '{value}' contains an empty label.",
                field=field,
                code="hostname_empty_label",
            )
        if len(label) > 63:
            raise ValidationError(
                f"Hostname label '{label}' exceeds 63 characters.",
                field=field,
                code="hostname_label_too_long",
            )
        if not _LABEL_RE.match(label):
            raise ValidationError(
                f"Hostname label '{label}' is invalid: alphanumeric and hyphens only, "
                "no leading/trailing hyphen, no underscore.",
                field=field,
                code="hostname_invalid_label",
            )
    return value


def validate_netbios_name(value: str, *, field: str = "netbios_name") -> str:
    """Validate an explicit NetBIOS computer name (Windows only).

    Windows derives this from the hostname by truncating to 15 characters, which
    can collide across a batch whose names differ only past that boundary
    (``pki-lab-prod-web01`` and ``pki-lab-prod-web02`` both truncate to
    ``PKI-LAB-PROD-WE``). Callers that care pass an explicit name instead.

    Stored upper-case by Windows; an all-numeric name is rejected because it is
    ambiguous with an IP address in several name-resolution paths.
    """
    if not value:
        raise ValidationError(
            "NetBIOS name must not be empty.", field=field, code="netbios_empty"
        )
    if len(value) > 15:
        raise ValidationError(
            f"NetBIOS name '{value}' is too long ({len(value)} chars, max 15).",
            field=field,
            code="netbios_too_long",
        )
    if not _NETBIOS_RE.match(value):
        raise ValidationError(
            f"Invalid NetBIOS name '{value}': letters, digits, '.', '-' and '_' only, "
            "and it may not start or end with punctuation.",
            field=field,
            code="netbios_invalid",
        )
    if value.isdigit():
        raise ValidationError(
            f"Invalid NetBIOS name '{value}': an all-numeric name is ambiguous with an "
            "IP address.",
            field=field,
            code="netbios_all_numeric",
        )
    return value


def validate_interface(value: str, *, field: str = "interface") -> str:
    """Validate an explicit network-interface name (e.g. ``ens192``, ``Ethernet0``)."""
    if not value:
        raise ValidationError(
            "Interface name must not be empty.", field=field, code="interface_empty"
        )
    if not _IFACE_RE.match(value):
        raise ValidationError(
            f"Invalid interface name '{value}': letters, digits, '.', ':', '-' and '_' "
            "only, max 15 characters, starting with a letter or digit.",
            field=field,
            code="interface_invalid",
        )
    return value


def validate_mac(value: str, *, field: str = "mac") -> str:
    """Validate a MAC address and normalise it to lower-case colon form.

    Accepts colon- or hyphen-separated input because Windows reports
    ``00-50-56-01-02-03`` while ESXi and Linux use colons.
    """
    if not value or not _MAC_RE.match(value):
        raise ValidationError(
            f"Invalid MAC address '{value}'. Expected format: XX:XX:XX:XX:XX:XX.",
            field=field,
            code="invalid_mac",
        )
    return value.replace("-", ":").lower()


def validate_ipv4(value: str, *, field: str | None = None) -> str:
    # ipaddress is stricter than a hand-rolled dotted-quad check: it rejects
    # ambiguous leading-zero octets (e.g. 192.168.001.001) and non-IPv4 input.
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        raise ValidationError(
            f"Invalid IPv4 address '{value}': expected dotted-quad format, octets 0–255.",
            field=field,
            code="invalid_ipv4",
        )
    return value


def validate_prefix(value, *, field: str = "prefix") -> int:
    try:
        n = int(value)
    except (ValueError, TypeError):
        raise ValidationError(
            f"Invalid prefix '{value}': must be an integer.",
            field=field,
            code="prefix_not_an_integer",
        )
    if not 1 <= n <= 32:
        raise ValidationError(
            f"Invalid prefix '{value}': must be between 1 and 32.",
            field=field,
            code="prefix_out_of_range",
        )
    return n


def validate_username(value: str, *, field: str = "username") -> str:
    """Local account name to reset; permissive across Linux and Windows conventions."""
    if not value:
        raise ValidationError(
            "Username must not be empty.", field=field, code="username_empty"
        )
    if len(value) > 32:
        raise ValidationError(
            f"Username too long ({len(value)} chars, max 32).",
            field=field,
            code="username_too_long",
        )
    if not _USERNAME_RE.match(value):
        raise ValidationError(
            f"Invalid username '{value}': must start with a letter or underscore and "
            "contain only letters, digits, '.', '-' or '_'.",
            field=field,
            code="username_invalid",
        )
    return value


def validate_password(value: str, *, field: str = "password") -> str:
    """Reject empty passwords and characters that can't be safely baked into a script."""
    if not value:
        raise ValidationError(
            "Password must not be empty.", field=field, code="password_empty"
        )
    for char, name in (("\n", "newline"), ("\r", "carriage return"), ("\x00", "null byte")):
        if char in value:
            raise ValidationError(
                f"Password must not contain a {name}.",
                field=field,
                code="password_forbidden_character",
            )
    return value
