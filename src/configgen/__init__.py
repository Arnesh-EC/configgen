"""configgen — generate per-VM first-boot config scripts (Linux shell / Windows PowerShell).

Public API: pure render functions that take validated inputs and return the script
text. File output and CLI/argparse concerns live in the caller.
"""

from configgen.linux import hostname as _linux_hostname
from configgen.linux import network as _linux_network
from configgen.linux import password as _linux_password
from configgen.windows import hostname as _windows_hostname
from configgen.windows import network as _windows_network
from configgen.windows import password as _windows_password
from configgen.models import NetworkConfig
from configgen.orchestrator import (
    OrchestratorAgentConfig,
    render_orchestrator_config,
)
from configgen.validators import (
    ValidationError,
    validate_hostname_rfc,
    validate_ipv4,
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


def _check_platform(platform: str) -> None:
    if platform not in PLATFORMS:
        raise ValidationError(
            f"Unknown platform '{platform}' (expected one of: {', '.join(PLATFORMS)})."
        )


def render_hostname(platform: str, hostname: str) -> str:
    """Render the hostname first-boot script for ``platform``; validates the hostname."""
    _check_platform(platform)
    validate_hostname_rfc(hostname)
    return _HOSTNAME_RENDERERS[platform](hostname)


def render_network(platform: str, cfg: NetworkConfig) -> str:
    """Render the network first-boot script for ``platform`` (``cfg`` is self-validating)."""
    _check_platform(platform)
    return _NETWORK_RENDERERS[platform](cfg)


def render_password(platform: str, username: str, password: str) -> str:
    """Render the password-change first-boot script for ``platform``; validates inputs."""
    _check_platform(platform)
    validate_username(username)
    validate_password(password)
    return _PASSWORD_RENDERERS[platform](username, password)


__all__ = [
    "PLATFORMS",
    "NetworkConfig",
    "OrchestratorAgentConfig",
    "ValidationError",
    "render_hostname",
    "render_network",
    "render_orchestrator_config",
    "render_password",
    "validate_hostname_rfc",
    "validate_ipv4",
    "validate_password",
    "validate_prefix",
    "validate_username",
]
