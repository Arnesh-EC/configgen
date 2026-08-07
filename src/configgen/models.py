"""Typed, self-validating configuration objects for config generation."""

from dataclasses import dataclass

from configgen.validators import (
    ValidationError,
    validate_interface,
    validate_ipv4,
    validate_mac,
    validate_prefix,
)

MODES = ("static", "dhcp")

#: Linux network stacks the generated script knows how to configure.
#: ``systemd-networkd`` is the historical (and default) assumption.
LINUX_BACKENDS = ("systemd-networkd", "netplan", "networkmanager")


@dataclass
class NetworkConfig:
    """Validated primary-interface network config for a generated first-boot script.

    - static: ``ip``, ``prefix``, ``gateway``, ``dns1`` required; ``dns2`` /
      ``dns_suffix`` optional.
    - dhcp:   ``ip`` / ``prefix`` / ``gateway`` must be unset; ``dns1`` / ``dns2`` /
      ``dns_suffix`` are optional static overrides.

    ``interface`` and ``mac`` are optional explicit NIC selectors. When neither is
    given the generated script falls back to its historical auto-detection (first
    physical non-loopback interface on Linux; first connected non-virtual adapter
    on Windows), which assumes a single-NIC VM. Supplying either one makes the
    choice deterministic on a multi-NIC guest — and on Windows it also drops the
    "adapter must already be Up at first boot" requirement, since the adapter is
    then selected by name/address rather than discovered by link state.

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
    interface: str | None = None
    mac: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValidationError(
                f"Unknown network mode '{self.mode}' (expected static or dhcp).",
                field="mode",
                code="invalid_mode",
            )

        if self.mode == "dhcp":
            conflicting = [
                name for name, val in (("ip", self.ip), ("prefix", self.prefix),
                                       ("gateway", self.gateway))
                if val is not None
            ]
            if conflicting:
                raise ValidationError(
                    f"{', '.join(conflicting)} cannot be set in dhcp mode.",
                    field=conflicting[0],
                    code="field_not_allowed_in_dhcp",
                )
            if self.dns2 is not None and self.dns1 is None:
                raise ValidationError(
                    "dns2 requires dns1.", field="dns2", code="dns2_requires_dns1"
                )
        else:  # static
            missing = [
                name for name, val in (("ip", self.ip), ("prefix", self.prefix),
                                       ("gateway", self.gateway), ("dns1", self.dns1))
                if val is None
            ]
            if missing:
                raise ValidationError(
                    f"static mode requires {', '.join(missing)}.",
                    field=missing[0],
                    code="field_required_in_static",
                )

        # Format-validate present fields; normalize prefix to int.
        for field_name, ip_value in (
            ("ip", self.ip),
            ("gateway", self.gateway),
            ("dns1", self.dns1),
            ("dns2", self.dns2),
        ):
            if ip_value is not None:
                validate_ipv4(ip_value, field=field_name)
        if self.prefix is not None:
            self.prefix = validate_prefix(self.prefix)
        if self.interface is not None:
            self.interface = validate_interface(self.interface)
        if self.mac is not None:
            self.mac = validate_mac(self.mac)
