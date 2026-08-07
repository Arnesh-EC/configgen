"""Render the pki-executor agent's install first-boot script.

This is the step that takes the agent binary + ``executor.toml`` staged on the
config ISO and turns them into an installed, registered Windows service. It ran
for a long time as a static hand-written asset in the PQC-Playground backend
(``src/app/assets/firstboot/_agent/40-install-executor.ps1``); it lives here so a
second consumer does not fork a second copy that then drifts.

The default rendering is byte-for-byte identical to that asset — see
``tests/test_executor_install.py``, which asserts it against a checked-in copy —
so a consumer can swap the static file for this renderer as a no-op.

Copy + install only, no role/PKI logic: provisioning is dispatched by the backend
after the agent phones home. The script does NOT start the service or reboot —
the first-boot runner owns the single reboot, which brings the AutoStart service
up.
"""

from dataclasses import dataclass

from configgen.quoting import ps_literal
from configgen.validators import ValidationError

#: Filenames must survive being pasted into a PowerShell literal *and* being a
#: legal Windows path component. Quoting handles the first; this handles the
#: second, and rejects path separators so a name cannot escape its directory.
_FORBIDDEN_IN_NAME = set('\\/:*?"<>|')


@dataclass(frozen=True)
class ExecutorInstallConfig:
    """Inputs for the agent install step.

    The defaults reproduce PQC-Playground's asset exactly. A second consumer that
    ships the same agent should leave them alone; they exist so a differently
    branded or differently named agent build does not need a forked script.
    """

    #: Name of the agent binary as staged on the ISO and installed on disk.
    binary_name: str = "pki-executor.exe"
    #: Name of the agent config as staged on the ISO (see ``render_executor_config``).
    config_name: str = "executor.toml"
    #: Directory under ``%ProgramFiles%`` for the binary.
    install_dir: str = "PkiExecutor"
    #: Directory under ``%ProgramData%`` for the config.
    data_dir: str = "PkiExecutor"
    #: Name the config takes once installed — must match the agent's
    #: ``config.rs`` ``default_path``.
    installed_config_name: str = "config.toml"


def _check_name(value: str, field: str) -> str:
    if not value:
        raise ValidationError(
            f"{field} must not be empty.", field=field, code="empty_name"
        )
    bad = sorted(set(value) & _FORBIDDEN_IN_NAME)
    if bad:
        raise ValidationError(
            f"Invalid {field} {value!r}: must not contain {' '.join(bad)}.",
            field=field,
            code="invalid_windows_name",
        )
    return value


_WINDOWS_TEMPLATE = """\
# Install the pki-executor agent from the firstboot payload (Phase F).
#
# The v2 firstboot runner stages ISO payload `files` to a transient directory
# exported as $env:FIRSTBOOT_FILES_DIR and deletes it afterwards — so this step
# COPIES the binary + config to persistent locations and registers the Windows
# service. It does NOT start the service or reboot: the runner owns the single
# reboot, which brings the AutoStart service up.
#
# Copy + install only — no role/PKI logic. Provisioning (CA install, etc.) is
# dispatched by the backend after the agent phones home.

$ErrorActionPreference = 'Stop'

if (-not $env:FIRSTBOOT_FILES_DIR) {{
    # A pre-v2 runner never sets this (it ignores the manifest's `files`), so the
    # payload was never staged. Fail loudly rather than with a confusing path error.
    throw 'FIRSTBOOT_FILES_DIR is not set — this base image predates the v2 firstboot runner; rebuild the golden image before enabling executor bundling.'
}}

$stagedBinary = Join-Path $env:FIRSTBOOT_FILES_DIR {binary_name}
$stagedConfig = Join-Path $env:FIRSTBOOT_FILES_DIR {config_name}

$installDir = Join-Path $env:ProgramFiles {install_dir}
$dataDir = Join-Path $env:ProgramData {data_dir}
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

$exePath = Join-Path $installDir {binary_name}
$configPath = Join-Path $dataDir {installed_config_name}   # matches config.rs default_path
Copy-Item -Path $stagedBinary -Destination $exePath -Force
Copy-Item -Path $stagedConfig -Destination $configPath -Force

# The config holds the agent's bearer token — lock it down to SYSTEM +
# Administrators (the token is also hashed-only on the backend, but defence in depth).
icacls $configPath /inheritance:r /grant 'SYSTEM:F' 'Administrators:F' | Out-Null

# Register the SCM service (AutoStart). The runner's reboot starts it; we do NOT.
& $exePath service install

Write-Output 'pki-executor installed'
"""


def render(cfg: ExecutorInstallConfig | None = None) -> str:
    """Return the executor-install first-boot PowerShell script."""
    cfg = cfg or ExecutorInstallConfig()
    for field in (
        "binary_name",
        "config_name",
        "install_dir",
        "data_dir",
        "installed_config_name",
    ):
        _check_name(getattr(cfg, field), field)
    return _WINDOWS_TEMPLATE.format(
        binary_name=ps_literal(cfg.binary_name),
        config_name=ps_literal(cfg.config_name),
        install_dir=ps_literal(cfg.install_dir),
        data_dir=ps_literal(cfg.data_dir),
        installed_config_name=ps_literal(cfg.installed_config_name),
    )
