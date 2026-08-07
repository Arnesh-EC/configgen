"""Machine-readable description of what each renderer accepts.

Every consumer so far has hand-mirrored configgen's field lists — which fields
exist, which are required, what validates them, what the defaults are — because
the dispatch tables in ``configgen/__init__.py`` are private and there was no
accessor. PQC-Playground mirrors them in two places and says so in a comment. A
second consumer would have made three.

This module is the single source of truth instead. A caller drives a form, a CSV
column mapping or a bulk-import validator straight off ``renderer_spec()``:

    for field in configgen.renderer_spec("windows", "network"):
        if field.required and field.name not in row:
            reject(f"row {i}: missing {field.name}")

The specs describe the *renderer's* inputs. They deliberately do not describe the
generated script's runtime behaviour, and they are not a substitute for calling
the renderer: the real validation still happens in ``configgen.validators`` and
``NetworkConfig.__post_init__``, and a spec's ``validate`` callable is the same
function those use, not a reimplementation of it.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from configgen.models import LINUX_BACKENDS, MODES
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

#: The renderer kinds ``renderer_spec`` knows about.
RENDERER_KINDS = (
    "hostname",
    "network",
    "password",
    "executor_config",
    "executor_install",
)

PLATFORMS = ("linux", "windows")


@dataclass(frozen=True)
class FieldSpec:
    """One input to one renderer."""

    #: Keyword name, matching the renderer's parameter or the ``NetworkConfig``
    #: attribute.
    name: str
    #: Coarse type, for form generation: ``"str"``, ``"int"`` or ``"enum"``.
    kind: str = "str"
    #: Whether the renderer fails without it. For ``network`` this is
    #: mode-dependent — see ``required_when``.
    required: bool = False
    #: Value used when the caller omits the field, or ``None`` if there is none.
    default: Any = None
    #: Permitted values when ``kind == "enum"``.
    choices: tuple[str, ...] | None = None
    #: The validator this field's value passes through, if any. Raises
    #: ``ValidationError``. Present so a caller can pre-validate a whole batch
    #: without rendering it.
    validate: Callable[..., Any] | None = None
    #: Never log, echo, or return this value over an API.
    secret: bool = False
    #: Non-empty when the field is required only in some modes, e.g.
    #: ``("static",)`` for ``ip``. Empty means ``required`` is unconditional.
    required_when: tuple[str, ...] = ()
    #: One-line human description, suitable as form help text.
    description: str = ""


def _hostname_fields(platform: str) -> list[FieldSpec]:
    fields = [
        FieldSpec(
            name="hostname",
            required=True,
            validate=validate_hostname_rfc,
            description="DNS hostname for the VM (RFC 952/1123).",
        )
    ]
    if platform == "windows":
        fields.append(
            FieldSpec(
                name="netbios_name",
                validate=validate_netbios_name,
                description=(
                    "Explicit 15-character NetBIOS name. Defaults to the hostname "
                    "truncated to 15 characters, which can collide across a batch."
                ),
            )
        )
    return fields


def _network_fields(platform: str) -> list[FieldSpec]:
    fields = [
        FieldSpec(
            name="mode",
            kind="enum",
            required=True,
            choices=MODES,
            default="static",
            description="Static addressing or DHCP.",
        ),
        FieldSpec(
            name="ip",
            validate=validate_ipv4,
            required_when=("static",),
            description="IPv4 address. Required for static, forbidden for dhcp.",
        ),
        FieldSpec(
            name="prefix",
            kind="int",
            validate=validate_prefix,
            required_when=("static",),
            description="Subnet prefix length, 1-32. Required for static, forbidden for dhcp.",
        ),
        FieldSpec(
            name="gateway",
            validate=validate_ipv4,
            required_when=("static",),
            description="Default gateway. Required for static, forbidden for dhcp.",
        ),
        FieldSpec(
            name="dns1",
            validate=validate_ipv4,
            required_when=("static",),
            description="Primary DNS server. Required for static; an optional override for dhcp.",
        ),
        FieldSpec(
            name="dns2",
            validate=validate_ipv4,
            description="Secondary DNS server. Requires dns1.",
        ),
        FieldSpec(
            name="dns_suffix",
            description="Connection-specific DNS search suffix.",
        ),
        FieldSpec(
            name="interface",
            validate=validate_interface,
            description=(
                "Explicit interface name. Defaults to auto-detecting the first "
                "physical NIC, which assumes a single-NIC VM."
            ),
        ),
        FieldSpec(
            name="mac",
            validate=validate_mac,
            description="Explicit NIC MAC address, as an alternative to `interface`.",
        ),
    ]
    if platform == "linux":
        fields.append(
            FieldSpec(
                name="backend",
                kind="enum",
                choices=LINUX_BACKENDS,
                default="systemd-networkd",
                description=(
                    "Which network stack the golden image runs. A wrong choice "
                    "leaves the VM on its original address."
                ),
            )
        )
    return fields


def _password_fields(_platform: str) -> list[FieldSpec]:
    return [
        FieldSpec(
            name="username",
            required=True,
            validate=validate_username,
            description="Existing local account whose password is reset.",
        ),
        FieldSpec(
            name="password",
            required=True,
            secret=True,
            validate=validate_password,
            description=(
                "New password. Baked into the config ISO in plaintext — the disc "
                "is not a secret store."
            ),
        ),
    ]


def _executor_config_fields(_platform: str) -> list[FieldSpec]:
    return [
        FieldSpec(
            name="vm_id",
            required=True,
            description="Backend's id for this VM; the agent presents it when phoning home.",
        ),
        FieldSpec(
            name="agent_token",
            required=True,
            secret=True,
            description="Bearer token the agent authenticates with.",
        ),
        FieldSpec(
            name="backend_url",
            required=True,
            description="Base URL the agent phones home to (http:// or https://).",
        ),
        FieldSpec(
            name="role",
            kind="enum",
            choices=("operator", "guest"),
            default="guest",
            description="Agent privilege role.",
        ),
        FieldSpec(
            name="log_level",
            default="info",
            description="Agent log level.",
        ),
    ]


def _executor_install_fields(platform: str) -> list[FieldSpec]:
    if platform != "windows":
        # The Linux renderer raises NotImplementedError; an empty spec would
        # imply "takes no inputs", which reads as supported.
        raise ValidationError(
            "There is no Linux executor-install renderer: the pki-executor agent "
            "is Windows-only.",
            field="platform",
            code="renderer_not_implemented",
        )
    return [
        FieldSpec(
            name="binary_name",
            default="pki-executor.exe",
            description="Agent binary name, as staged on the ISO and installed.",
        ),
        FieldSpec(
            name="config_name",
            default="executor.toml",
            description="Agent config name as staged on the ISO.",
        ),
        FieldSpec(
            name="install_dir",
            default="PkiExecutor",
            description="Directory under %ProgramFiles% for the binary.",
        ),
        FieldSpec(
            name="data_dir",
            default="PkiExecutor",
            description="Directory under %ProgramData% for the config.",
        ),
        FieldSpec(
            name="installed_config_name",
            default="config.toml",
            description="Config filename once installed; must match the agent's default_path.",
        ),
    ]


_SPEC_BUILDERS = {
    "hostname": _hostname_fields,
    "network": _network_fields,
    "password": _password_fields,
    "executor_config": _executor_config_fields,
    "executor_install": _executor_install_fields,
}


def renderer_kinds() -> tuple[str, ...]:
    """Return the renderer kinds that ``renderer_spec`` accepts."""
    return RENDERER_KINDS


def renderer_spec(platform: str, kind: str) -> list[FieldSpec]:
    """Return the input fields for one renderer.

    Raises ``ValidationError`` for an unknown platform or kind, and for
    ``("linux", "executor_install")`` which has no implementation.
    """
    if platform not in PLATFORMS:
        raise ValidationError(
            f"Unknown platform '{platform}' (expected one of: {', '.join(PLATFORMS)}).",
            field="platform",
            code="unknown_platform",
        )
    if kind not in _SPEC_BUILDERS:
        raise ValidationError(
            f"Unknown renderer kind '{kind}' "
            f"(expected one of: {', '.join(RENDERER_KINDS)}).",
            field="kind",
            code="unknown_renderer_kind",
        )
    return _SPEC_BUILDERS[kind](platform)
