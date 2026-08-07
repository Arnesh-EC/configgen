"""Tests for the six script renderers.

Three layers, each catching something the others cannot:

1. Golden snapshots — the exact bytes, so an unintended template edit shows up
   as a reviewable diff.
2. Parser checks — every generated script is fed to real `bash -n` and the real
   PowerShell parser. A golden file happily pins a syntactically broken script;
   this layer is what stops one shipping.
3. Behavioural assertions — that a value actually reached the script, that DHCP
   omits static keys, that secrets are quoted rather than interpolated.
"""

import shutil
import subprocess

import pytest

import configgen
from configgen import ExecutorInstallConfig, NetworkConfig

PLATFORMS = ("linux", "windows")
BACKENDS = ("systemd-networkd", "netplan", "networkmanager")

STATIC_MIN = dict(mode="static", ip="10.20.0.5", prefix=24, gateway="10.20.0.1", dns1="10.20.0.2")
STATIC_FULL = dict(
    **STATIC_MIN, dns2="10.20.0.3", dns_suffix="ec.lab", interface="ens192"
)


def _net(**kwargs) -> NetworkConfig:
    return NetworkConfig(**kwargs)


# --------------------------------------------------------------------------- #
# Syntax: the generated scripts must actually parse                           #
# --------------------------------------------------------------------------- #
def _assert_bash_parses(script: str, tmp_path):
    path = tmp_path / "s.sh"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def _assert_pwsh_parses(script: str, tmp_path):
    path = tmp_path / "s.ps1"
    path.write_text(script, encoding="utf-8")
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


needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
needs_pwsh = pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh not available")

# A value that is hostile in both languages at once.
HOSTILE = "x'y\"z$(whoami)`w;rm -rf /|:‘’"


@needs_bash
@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("cfg_kwargs", [STATIC_MIN, STATIC_FULL, dict(mode="dhcp")])
def test_linux_network_parses(backend, cfg_kwargs, tmp_path):
    _assert_bash_parses(
        configgen.render_network("linux", _net(**cfg_kwargs), backend), tmp_path
    )


@needs_bash
def test_linux_hostname_and_password_parse(tmp_path):
    _assert_bash_parses(configgen.render_hostname("linux", "web01.ec.lab"), tmp_path)
    _assert_bash_parses(
        configgen.render_password("linux", "root", HOSTILE), tmp_path
    )


@needs_pwsh
@pytest.mark.parametrize("cfg_kwargs", [STATIC_MIN, STATIC_FULL, dict(mode="dhcp")])
def test_windows_network_parses(cfg_kwargs, tmp_path):
    _assert_pwsh_parses(configgen.render_network("windows", _net(**cfg_kwargs)), tmp_path)


@needs_pwsh
def test_windows_hostname_and_password_parse(tmp_path):
    _assert_pwsh_parses(configgen.render_hostname("windows", "web01.ec.lab"), tmp_path)
    _assert_pwsh_parses(
        configgen.render_hostname("windows", "web01.ec.lab", netbios_name="WEB01"),
        tmp_path,
    )
    _assert_pwsh_parses(
        configgen.render_password("windows", "Administrator", HOSTILE), tmp_path
    )


@needs_pwsh
def test_hostile_values_do_not_break_windows_network(tmp_path):
    """A hostile DNS suffix is data, not code."""
    cfg = _net(mode="dhcp", dns_suffix=HOSTILE)
    _assert_pwsh_parses(configgen.render_network("windows", cfg), tmp_path)


@needs_bash
def test_hostile_values_do_not_break_linux_network(tmp_path):
    cfg = _net(mode="dhcp", dns_suffix=HOSTILE)
    for backend in BACKENDS:
        _assert_bash_parses(configgen.render_network("linux", cfg, backend), tmp_path)


# --------------------------------------------------------------------------- #
# Golden snapshots                                                            #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("platform", PLATFORMS)
def test_hostname_golden(platform, golden):
    golden(f"hostname-{platform}.txt", configgen.render_hostname(platform, "web01.ec.lab"))


def test_hostname_windows_netbios_golden(golden):
    golden(
        "hostname-windows-netbios.txt",
        configgen.render_hostname("windows", "web01.ec.lab", netbios_name="WEB01"),
    )


@pytest.mark.parametrize("platform", PLATFORMS)
def test_password_golden(platform, golden):
    golden(
        f"password-{platform}.txt",
        configgen.render_password(platform, "Administrator", "S3cr3t!pa's"),
    )


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize(
    "label,cfg_kwargs",
    [("static", STATIC_FULL), ("dhcp", dict(mode="dhcp", dns1="1.1.1.1"))],
)
def test_linux_network_golden(backend, label, cfg_kwargs, golden):
    golden(
        f"network-linux-{backend}-{label}.txt",
        configgen.render_network("linux", _net(**cfg_kwargs), backend),
    )


@pytest.mark.parametrize(
    "label,cfg_kwargs",
    [("static", STATIC_FULL), ("dhcp", dict(mode="dhcp", dns1="1.1.1.1"))],
)
def test_windows_network_golden(label, cfg_kwargs, golden):
    golden(
        f"network-windows-{label}.txt",
        configgen.render_network("windows", _net(**cfg_kwargs)),
    )


# --------------------------------------------------------------------------- #
# Behaviour                                                                   #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("platform", PLATFORMS)
def test_hostname_reaches_the_script(platform):
    assert "web01.ec.lab" in configgen.render_hostname(platform, "web01.ec.lab")


def test_windows_netbios_override_is_used_for_rename():
    """The override must drive Rename-Computer, not just the registry fallback —
    otherwise an explicit short name is ignored on the path that usually wins."""
    script = configgen.render_hostname(
        "windows", "a-very-long-hostname", netbios_name="SHORT"
    )
    assert "netbios_name = 'SHORT'" in script
    assert "Rename-Computer -NewName $netbiosName" in script


def test_windows_hostname_without_override_omits_the_key():
    """The key must be absent from the $cfg hashtable (the template still
    references it in its ContainsKey guard, which is what makes absence work)."""
    script = configgen.render_hostname("windows", "web01")
    cfg_block = script.split("$cfg = @{")[1].split("}")[0]
    assert "netbios_name" not in cfg_block
    assert "hostname = 'web01'" in cfg_block


@pytest.mark.parametrize("platform", PLATFORMS)
def test_dhcp_omits_static_values(platform):
    script = configgen.render_network(platform, _net(mode="dhcp"))
    assert "10.20.0" not in script


def test_windows_dhcp_omits_static_keys():
    """The PowerShell config hashtable is read with ContainsKey, so an absent key
    is how DHCP mode is expressed."""
    script = configgen.render_network("windows", _net(mode="dhcp"))
    cfg_block = script.split("$cfg = @{")[1].split("}")[0]
    for key in ("ip", "prefix", "gateway"):
        assert f"{key} " not in cfg_block


def test_linux_backend_selects_the_right_stack():
    cfg = _net(**STATIC_MIN)
    networkd = configgen.render_network("linux", cfg, "systemd-networkd")
    netplan = configgen.render_network("linux", cfg, "netplan")
    nm = configgen.render_network("linux", cfg, "networkmanager")

    assert "/etc/systemd/network/10-wired.network" in networkd
    assert "netplan" not in networkd and "nmcli" not in networkd

    assert "/etc/netplan/50-firstboot.yaml" in netplan
    assert "netplan apply" in netplan
    assert "nmcli" not in netplan

    assert "nmcli connection add" in nm
    assert "/etc/netplan" not in nm


def test_linux_default_backend_is_systemd_networkd():
    cfg = _net(**STATIC_MIN)
    assert configgen.render_network("linux", cfg) == configgen.render_network(
        "linux", cfg, "systemd-networkd"
    )


def test_unknown_linux_backend_rejected():
    with pytest.raises(configgen.ValidationError) as exc:
        configgen.render_network("linux", _net(mode="dhcp"), "ifupdown")
    assert exc.value.code == "invalid_linux_backend"


def test_backend_rejected_for_windows():
    with pytest.raises(configgen.ValidationError) as exc:
        configgen.render_network("windows", _net(mode="dhcp"), "netplan")
    assert exc.value.code == "backend_not_supported"


@pytest.mark.parametrize("backend", BACKENDS)
def test_explicit_interface_reaches_linux_script(backend):
    cfg = _net(mode="dhcp", interface="ens224")
    script = configgen.render_network("linux", cfg, backend)
    assert "want_iface='ens224'" in script


@pytest.mark.parametrize("backend", BACKENDS)
def test_explicit_mac_reaches_linux_script(backend):
    cfg = _net(mode="dhcp", mac="00-50-56-AA-BB-CC")
    script = configgen.render_network("linux", cfg, backend)
    # Normalised to lower-case colon form by the validator.
    assert "want_mac='00:50:56:aa:bb:cc'" in script


def test_explicit_selectors_reach_windows_script():
    script = configgen.render_network(
        "windows", _net(mode="dhcp", interface="Ethernet1")
    )
    assert "interface  = 'Ethernet1'" in script
    assert "Get-NetAdapter -Name $wantIface" in script


def test_windows_auto_detect_still_requires_link_up():
    """Unchanged legacy behaviour when no selector is given — the explicit path is
    the one that drops the requirement."""
    script = configgen.render_network("windows", _net(mode="dhcp"))
    assert "$_.Status -eq 'Up'" in script


@pytest.mark.parametrize("platform", PLATFORMS)
def test_password_is_quoted_not_interpolated(platform):
    """The password must appear inside a literal, and its metacharacters must not
    be able to start a subexpression."""
    script = configgen.render_password(platform, "root", "a'b$(whoami)")
    assert "$(whoami)" in script  # present as data ...
    if platform == "windows":
        assert "password = 'a''b$(whoami)'" in script  # ... inside a verbatim literal
    else:
        assert "password='a'\\''b$(whoami)'" in script


@pytest.mark.parametrize("platform", PLATFORMS)
def test_password_never_echoed(platform):
    script = configgen.render_password(platform, "root", "SUPERSECRET")
    body = script.split("password", 2)[-1]
    assert "echo \"password: SUPERSECRET" not in body
    assert "password hidden" in script


def test_unknown_platform_rejected():
    for call in (
        lambda: configgen.render_hostname("solaris", "x"),
        lambda: configgen.render_network("solaris", _net(mode="dhcp")),
        lambda: configgen.render_password("solaris", "root", "pw"),
        lambda: configgen.render_executor_install("solaris"),
    ):
        with pytest.raises(configgen.ValidationError) as exc:
            call()
        assert exc.value.code == "unknown_platform"


# --------------------------------------------------------------------------- #
# Executor install                                                            #
# --------------------------------------------------------------------------- #
def test_executor_install_linux_is_an_explicit_stub():
    with pytest.raises(NotImplementedError, match="Windows-only"):
        configgen.render_executor_install("linux")


def test_executor_install_custom_names():
    script = configgen.render_executor_install(
        "windows", ExecutorInstallConfig(binary_name="ec-agent.exe", install_dir="EcAgent")
    )
    assert "'ec-agent.exe'" in script
    assert "'EcAgent'" in script
    assert "pki-executor.exe" not in script


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(binary_name=""),
        dict(binary_name="../escape.exe"),
        dict(install_dir="a\\b"),
        dict(installed_config_name="a:b"),
        dict(config_name="a?b"),
    ],
)
def test_executor_install_rejects_bad_names(kwargs):
    with pytest.raises(configgen.ValidationError):
        configgen.render_executor_install("windows", ExecutorInstallConfig(**kwargs))


@needs_pwsh
def test_executor_install_parses(tmp_path):
    _assert_pwsh_parses(configgen.render_executor_install("windows"), tmp_path)
