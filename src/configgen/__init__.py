"""configgen — generate per-VM first-boot config scripts (Linux shell / Windows PowerShell).

Public API: pure render functions that take validated inputs and return the script
text. File output and CLI/argparse concerns live in the caller.

Every renderer is a pure ``(inputs) -> str`` with no filesystem, network or
subprocess access, so callers may run them at any concurrency.

``renderer_spec(platform, kind)`` describes each renderer's inputs so a caller can
drive a form or validate a bulk import without hand-mirroring the field list.
"""

from configgen.linux import executor_install as _linux_executor_install
from configgen.linux import hostname as _linux_hostname
from configgen.linux import network as _linux_network
from configgen.linux import password as _linux_password
from configgen.windows import executor_install as _windows_executor_install
from configgen.windows import hostname as _windows_hostname
from configgen.windows import network as _windows_network
from configgen.windows import password as _windows_password
from configgen.models import LINUX_BACKENDS, NetworkConfig
from configgen.executor import (
    ExecutorAgentConfig,
    render_executor_config,
)
from configgen.windows.executor_install import ExecutorInstallConfig
from configgen.quoting import ps_literal, sh_literal
from configgen.schema import (
    RENDERER_KINDS,
    FieldSpec,
    renderer_kinds,
    renderer_spec,
)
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

PLATFORMS = ("linux", "windows")

_HOSTNAME_RENDERERS = {
    "linux": _linux_hostname.render,
    "windows": _windows_hostname.render,
}
_NETWORK_RENDERERS = {
    "linux": _linux_network.render,
    "windows": _windows_network.render,
}
_PASSWORD_RENDERERS = {
    "linux": _linux_password.render,
    "windows": _windows_password.render,
}
_EXECUTOR_INSTALL_RENDERERS = {
    "linux": _linux_executor_install.render,
    "windows": _windows_executor_install.render,
}


def _check_platform(platform: str) -> None:
    if platform not in PLATFORMS:
        raise ValidationError(
            f"Unknown platform '{platform}' (expected one of: {', '.join(PLATFORMS)}).",
            field="platform",
            code="unknown_platform",
        )


def render_hostname(
    platform: str, hostname: str, netbios_name: str | None = None
) -> str:
    """Render the hostname first-boot script for ``platform``; validates the hostname.

    ``netbios_name`` overrides the 15-character NetBIOS name Windows derives by
    truncating ``hostname`` — truncation can collide across a bulk batch. It is
    accepted and ignored on Linux, so one field set can drive both platforms.
    """
    _check_platform(platform)
    validate_hostname_rfc(hostname)
    if netbios_name is not None:
        validate_netbios_name(netbios_name)
    return _HOSTNAME_RENDERERS[platform](hostname, netbios_name)


def render_network(platform: str, cfg: NetworkConfig, backend: str | None = None) -> str:
    """Render the network first-boot script for ``platform`` (``cfg`` is self-validating).

    ``backend`` selects the Linux network stack (``systemd-networkd`` by default,
    or ``netplan`` / ``networkmanager``); it must not be set for Windows, which
    has a single one.
    """
    _check_platform(platform)
    if platform == "windows":
        if backend is not None:
            raise ValidationError(
                "backend is a Linux-only option; Windows has a single network stack.",
                field="backend",
                code="backend_not_supported",
            )
        return _NETWORK_RENDERERS[platform](cfg)
    if backend is None:
        return _NETWORK_RENDERERS[platform](cfg)
    return _NETWORK_RENDERERS[platform](cfg, backend)


def render_password(platform: str, username: str, password: str) -> str:
    """Render the password-change first-boot script for ``platform``; validates inputs."""
    _check_platform(platform)
    validate_username(username)
    validate_password(password)
    return _PASSWORD_RENDERERS[platform](username, password)


def render_executor_install(
    platform: str, cfg: ExecutorInstallConfig | None = None
) -> str:
    """Render the executor-agent install first-boot script for ``platform``.

    Installs the agent binary and config staged on the config ISO and registers
    the service; it does not start it or reboot. Raises ``NotImplementedError``
    for Linux — the agent is Windows-only.
    """
    _check_platform(platform)
    return _EXECUTOR_INSTALL_RENDERERS[platform](cfg)


__all__ = [
    "LINUX_BACKENDS",
    "PLATFORMS",
    "RENDERER_KINDS",
    "ExecutorAgentConfig",
    "ExecutorInstallConfig",
    "FieldSpec",
    "NetworkConfig",
    "ValidationError",
    "ps_literal",
    "render_executor_config",
    "render_executor_install",
    "render_hostname",
    "render_network",
    "render_password",
    "renderer_kinds",
    "renderer_spec",
    "sh_literal",
    "validate_hostname_rfc",
    "validate_interface",
    "validate_ipv4",
    "validate_mac",
    "validate_netbios_name",
    "validate_password",
    "validate_prefix",
    "validate_username",
]
