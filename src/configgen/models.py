"""Typed, self-validating configuration objects for config generation."""

from dataclasses import dataclass

from configgen.validators import (
    ValidationError,
    validate_ipv4,
    validate_prefix,
)

MODES = ("static", "dhcp")


@dataclass
class NetworkConfig:
    """Validated primary-interface network config for a generated first-boot script.

    - static: ``ip``, ``prefix``, ``gateway``, ``dns1`` required; ``dns2`` /
      ``dns_suffix`` optional.
    - dhcp:   ``ip`` / ``prefix`` / ``gateway`` must be unset; ``dns1`` / ``dns2`` /
      ``dns_suffix`` are optional static overrides.

    Construction validates the static/DHCP contract and the field formats, raising
    ``ValidationError`` — so any caller (CLI, API) gets a guaranteed-valid object.
    """

    mode: str
    ip: str | None = None
    prefix: int | None = None
    gateway: str | None = None
    dns1: str | None = None
    dns2: str | None = None
    dns_suffix: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValidationError(
                f"Unknown network mode '{self.mode}' (expected static or dhcp)."
            )

        if self.mode == "dhcp":
            conflicting = [
                name for name, val in (("ip", self.ip), ("prefix", self.prefix),
                                       ("gateway", self.gateway))
                if val is not None
            ]
            if conflicting:
                raise ValidationError(
                    f"{', '.join(conflicting)} cannot be set in dhcp mode."
                )
            if self.dns2 is not None and self.dns1 is None:
                raise ValidationError("dns2 requires dns1.")
        else:  # static
            missing = [
                name for name, val in (("ip", self.ip), ("prefix", self.prefix),
                                       ("gateway", self.gateway), ("dns1", self.dns1))
                if val is None
            ]
            if missing:
                raise ValidationError(f"static mode requires {', '.join(missing)}.")

        # Format-validate present fields; normalize prefix to int.
        for ip_value in (self.ip, self.gateway, self.dns1, self.dns2):
            if ip_value is not None:
                validate_ipv4(ip_value)
        if self.prefix is not None:
            self.prefix = validate_prefix(self.prefix)
