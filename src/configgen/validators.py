"""
validators.py — argparse input validators for the config-script generators.

These cover generic networking/hostname inputs (not VM-specific), so they live
here rather than in the deployment-automation vmlib. IP validation uses the
stdlib `ipaddress` module; hostname validation uses an RFC 952/1123 regex.

Each validator raises argparse.ArgumentTypeError on bad input so it can be used
directly as an argparse `type=`.
"""

import argparse
import ipaddress
import re

_LABEL_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$")


def validate_hostname_rfc(value: str) -> str:
    """RFC 952/1123: labels ≤63 chars, total ≤253, alphanumeric+hyphens, no leading/trailing hyphen, no underscore."""
    if len(value) > 253:
        raise argparse.ArgumentTypeError(
            f"Hostname too long ({len(value)} chars, max 253)."
        )
    for label in value.split("."):
        if not label:
            raise argparse.ArgumentTypeError(
                f"Hostname '{value}' contains an empty label."
            )
        if len(label) > 63:
            raise argparse.ArgumentTypeError(
                f"Hostname label '{label}' exceeds 63 characters."
            )
        if not _LABEL_RE.match(label):
            raise argparse.ArgumentTypeError(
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
        raise argparse.ArgumentTypeError(
            f"Invalid IPv4 address '{value}': expected dotted-quad format, octets 0–255."
        )
    return value


def validate_prefix(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid prefix '{value}': must be an integer."
        )
    if not 1 <= n <= 32:
        raise argparse.ArgumentTypeError(
            f"Invalid prefix '{value}': must be between 1 and 32."
        )
    return n
