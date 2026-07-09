"""Input validators for config generation.

These raise `ValidationError` (a `ValueError` subclass) rather than an argparse
type, so they're reusable by any caller — CLI, REST API, or direct library use.
The CLI adapts `ValidationError` into argparse errors. IPv4 validation uses the
stdlib `ipaddress` module; hostname validation uses an RFC 952/1123 regex.
"""

import ipaddress
import re


class ValidationError(ValueError):
    """Raised when a config input fails validation."""


_LABEL_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$")
# Account name: start with a letter or underscore, then letters/digits/._- .
# Permissive enough for both Linux logins (root) and Windows accounts (Administrator).
_USERNAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]*$")


def validate_hostname_rfc(value: str) -> str:
    """RFC 952/1123: labels ≤63 chars, total ≤253, alphanumeric+hyphens, no leading/trailing hyphen, no underscore."""
    if len(value) > 253:
        raise ValidationError(f"Hostname too long ({len(value)} chars, max 253).")
    for label in value.split("."):
        if not label:
            raise ValidationError(f"Hostname '{value}' contains an empty label.")
        if len(label) > 63:
            raise ValidationError(f"Hostname label '{label}' exceeds 63 characters.")
        if not _LABEL_RE.match(label):
            raise ValidationError(
                f"Hostname label '{label}' is invalid: alphanumeric and hyphens only, "
                "no leading/trailing hyphen, no underscore."
            )
    return value


def validate_ipv4(value: str) -> str:
    # ipaddress is stricter than a hand-rolled dotted-quad check: it rejects
    # ambiguous leading-zero octets (e.g. 192.168.001.001) and non-IPv4 input.
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        raise ValidationError(
            f"Invalid IPv4 address '{value}': expected dotted-quad format, octets 0–255."
        )
    return value


def validate_prefix(value) -> int:
    try:
        n = int(value)
    except (ValueError, TypeError):
        raise ValidationError(f"Invalid prefix '{value}': must be an integer.")
    if not 1 <= n <= 32:
        raise ValidationError(f"Invalid prefix '{value}': must be between 1 and 32.")
    return n


def validate_username(value: str) -> str:
    """Local account name to reset; permissive across Linux and Windows conventions."""
    if not value:
        raise ValidationError("Username must not be empty.")
    if len(value) > 32:
        raise ValidationError(f"Username too long ({len(value)} chars, max 32).")
    if not _USERNAME_RE.match(value):
        raise ValidationError(
            f"Invalid username '{value}': must start with a letter or underscore and "
            "contain only letters, digits, '.', '-' or '_'."
        )
    return value


def validate_password(value: str) -> str:
    """Reject empty passwords and characters that can't be safely baked into a script."""
    if not value:
        raise ValidationError("Password must not be empty.")
    for char, name in (("\n", "newline"), ("\r", "carriage return"), ("\x00", "null byte")):
        if char in value:
            raise ValidationError(f"Password must not contain a {name}.")
    return value
