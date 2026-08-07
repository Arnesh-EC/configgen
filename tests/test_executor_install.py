"""Tests for the executor-agent install renderer.

The load-bearing test is the first one: the default rendering must equal
PQC-Playground's static asset byte for byte, so that consumer can delete its copy
and call this instead as a no-op rather than as a change to what runs at first
boot on every provisioned VM.

``tests/data/40-install-executor.ps1`` is a verbatim copy of that asset. If this
test fails, either the renderer drifted or the asset changed upstream — decide
which before touching either.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

import configgen
from configgen import ExecutorInstallConfig
from configgen.validators import ValidationError

ASSET = Path(__file__).parent / "data" / "40-install-executor.ps1"


def test_default_rendering_matches_the_playground_asset():
    assert configgen.render_executor_install("windows") == ASSET.read_text(
        encoding="utf-8"
    )


def test_default_config_equals_no_config():
    assert configgen.render_executor_install(
        "windows", ExecutorInstallConfig()
    ) == configgen.render_executor_install("windows")


def test_linux_raises_not_implemented():
    """Deliberately NotImplementedError, not ValidationError: the caller asked for
    something coherent that does not exist yet."""
    with pytest.raises(NotImplementedError) as exc:
        configgen.render_executor_install("linux")
    assert "Windows-only" in str(exc.value)


def test_custom_names_are_substituted_everywhere():
    cfg = ExecutorInstallConfig(
        binary_name="ec-agent.exe",
        config_name="agent.toml",
        install_dir="EcAgent",
        data_dir="EcAgentData",
        installed_config_name="settings.toml",
    )
    script = configgen.render_executor_install("windows", cfg)
    for value in (
        "'ec-agent.exe'",
        "'agent.toml'",
        "'EcAgent'",
        "'EcAgentData'",
        "'settings.toml'",
    ):
        assert value in script
    for stale in ("pki-executor.exe", "executor.toml", "PkiExecutor", "config.toml"):
        assert stale not in script


def test_binary_name_appears_for_both_staged_and_installed_paths():
    """The binary name is used twice — staged on the ISO and installed on disk —
    and a substitution that only caught one would produce a script that copies a
    file to a name the service registration then cannot find."""
    script = configgen.render_executor_install(
        "windows", ExecutorInstallConfig(binary_name="ec-agent.exe")
    )
    assert script.count("'ec-agent.exe'") == 2


def test_script_does_not_start_the_service():
    """The runner owns the single reboot, which is what starts the service."""
    script = configgen.render_executor_install("windows")
    assert "service install" in script
    assert "service start" not in script
    assert "Start-Service" not in script
    assert "Restart-Computer" not in script


def test_script_locks_down_the_config_acl():
    """The config carries the agent's bearer token."""
    script = configgen.render_executor_install("windows")
    assert "icacls $configPath /inheritance:r" in script
    assert "'SYSTEM:F' 'Administrators:F'" in script


def test_script_fails_loudly_on_a_pre_v2_runner():
    script = configgen.render_executor_install("windows")
    assert "if (-not $env:FIRSTBOOT_FILES_DIR)" in script
    assert "throw" in script


@pytest.mark.parametrize(
    "kwargs,field",
    [
        (dict(binary_name=""), "binary_name"),
        (dict(config_name=""), "config_name"),
        (dict(install_dir="a/b"), "install_dir"),
        (dict(install_dir="a\\b"), "install_dir"),
        (dict(data_dir="a:b"), "data_dir"),
        (dict(installed_config_name="a*b"), "installed_config_name"),
        (dict(binary_name='a"b'), "binary_name"),
        (dict(binary_name="a<b"), "binary_name"),
        (dict(binary_name="a|b"), "binary_name"),
    ],
)
def test_rejects_names_that_are_not_legal_path_components(kwargs, field):
    """Quoting keeps these inert as PowerShell, but a path separator would still
    write outside the intended directory — that is a path problem, not a quoting
    one, so it is rejected rather than escaped."""
    with pytest.raises(ValidationError) as exc:
        configgen.render_executor_install("windows", ExecutorInstallConfig(**kwargs))
    assert exc.value.field == field


def test_hostile_but_legal_name_is_quoted_not_executed():
    script = configgen.render_executor_install(
        "windows", ExecutorInstallConfig(binary_name="a'; whoami; $x='.exe")
    )
    assert "'a''; whoami; $x=''.exe'" in script


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh not available")
@pytest.mark.parametrize(
    "cfg",
    [
        ExecutorInstallConfig(),
        ExecutorInstallConfig(binary_name="a'b.exe", install_dir="dir with space"),
    ],
)
def test_rendered_script_parses(cfg, tmp_path):
    path = tmp_path / "install.ps1"
    path.write_text(configgen.render_executor_install("windows", cfg), encoding="utf-8")
    check = (
        "$t=$null;$e=$null;"
        f"[System.Management.Automation.Language.Parser]::ParseFile('{path}',"
        "[ref]$t,[ref]$e)|Out-Null;"
        "if($e.Count){$e|ForEach-Object{Write-Error $_.Message};exit 1}"
    )
    result = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", check],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
