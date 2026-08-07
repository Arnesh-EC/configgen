"""Tests for the introspectable renderer schema.

The schema's whole value is that it does not drift from the renderers, so most
of these tests check the two against each other rather than against a literal
list — a hand-written expectation here would just be a fourth hand-mirror.
"""

import inspect

import pytest

import configgen
from configgen import FieldSpec, NetworkConfig, renderer_kinds, renderer_spec
from configgen.validators import ValidationError

PLATFORMS = ("linux", "windows")


def test_renderer_kinds_is_the_documented_set():
    assert renderer_kinds() == (
        "hostname",
        "network",
        "password",
        "executor_config",
        "executor_install",
    )


@pytest.mark.parametrize("platform", PLATFORMS)
@pytest.mark.parametrize("kind", configgen.RENDERER_KINDS)
def test_every_spec_is_well_formed(platform, kind):
    if (platform, kind) == ("linux", "executor_install"):
        pytest.skip("no Linux executor-install renderer")
    fields = renderer_spec(platform, kind)
    assert fields, "a renderer with no fields is almost certainly a mistake"
    assert all(isinstance(f, FieldSpec) for f in fields)
    names = [f.name for f in fields]
    assert len(names) == len(set(names)), f"duplicate field names: {names}"
    for field in fields:
        assert field.kind in ("str", "int", "enum")
        assert field.description, f"{kind}.{field.name} has no description"
        if field.kind == "enum":
            assert field.choices, f"{kind}.{field.name} is an enum with no choices"
            if field.default is not None:
                assert field.default in field.choices
        if field.validate is not None:
            assert callable(field.validate)


def test_unknown_platform_and_kind_rejected():
    with pytest.raises(ValidationError) as exc:
        renderer_spec("solaris", "hostname")
    assert exc.value.code == "unknown_platform"

    with pytest.raises(ValidationError) as exc:
        renderer_spec("linux", "firewall")
    assert exc.value.code == "unknown_renderer_kind"


def test_linux_executor_install_has_no_spec():
    """An empty field list would read as 'takes no inputs', i.e. supported."""
    with pytest.raises(ValidationError) as exc:
        renderer_spec("linux", "executor_install")
    assert exc.value.code == "renderer_not_implemented"


# --------------------------------------------------------------------------- #
# The schema must match the renderers it describes                            #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("platform", PLATFORMS)
def test_network_spec_matches_networkconfig_fields(platform):
    """Every non-backend network field must be a real NetworkConfig attribute,
    and every NetworkConfig attribute must be described."""
    spec_names = {f.name for f in renderer_spec(platform, "network")} - {"backend"}
    model_names = set(NetworkConfig.__dataclass_fields__)
    assert spec_names == model_names


@pytest.mark.parametrize("platform", PLATFORMS)
def test_hostname_spec_matches_renderer_signature(platform):
    spec_names = {f.name for f in renderer_spec(platform, "hostname")}
    params = set(inspect.signature(configgen.render_hostname).parameters) - {"platform"}
    # Linux accepts netbios_name and ignores it, so the renderer's parameters are
    # a superset of what the Linux spec advertises.
    assert spec_names <= params
    assert "hostname" in spec_names
    assert ("netbios_name" in spec_names) == (platform == "windows")


@pytest.mark.parametrize("platform", PLATFORMS)
def test_password_spec_matches_renderer_signature(platform):
    spec_names = {f.name for f in renderer_spec(platform, "password")}
    params = set(inspect.signature(configgen.render_password).parameters) - {"platform"}
    assert spec_names == params


def test_executor_config_spec_matches_dataclass():
    spec_names = {f.name for f in renderer_spec("windows", "executor_config")}
    assert spec_names == set(configgen.ExecutorAgentConfig.__dataclass_fields__)


def test_executor_install_spec_matches_dataclass():
    spec_names = {f.name for f in renderer_spec("windows", "executor_install")}
    assert spec_names == set(configgen.ExecutorInstallConfig.__dataclass_fields__)


def test_executor_install_defaults_match_the_dataclass():
    """The spec's defaults are what a form pre-fills; if they drift from the
    dataclass the form lies about what happens on submit."""
    actual = configgen.ExecutorInstallConfig()
    for field in renderer_spec("windows", "executor_install"):
        assert field.default == getattr(actual, field.name)


def test_linux_network_backend_default_matches_the_renderer():
    from configgen.linux.network import DEFAULT_BACKEND

    backend = next(
        f for f in renderer_spec("linux", "network") if f.name == "backend"
    )
    assert backend.default == DEFAULT_BACKEND
    assert backend.choices == configgen.LINUX_BACKENDS


def test_windows_network_has_no_backend_field():
    assert not [f for f in renderer_spec("windows", "network") if f.name == "backend"]


# --------------------------------------------------------------------------- #
# Requiredness                                                                #
# --------------------------------------------------------------------------- #
def test_static_only_fields_are_marked_conditional():
    fields = {f.name: f for f in renderer_spec("linux", "network")}
    for name in ("ip", "prefix", "gateway", "dns1"):
        assert fields[name].required_when == ("static",), name
        assert not fields[name].required, f"{name} is not unconditionally required"
    assert fields["mode"].required
    for name in ("dns2", "dns_suffix", "interface", "mac"):
        assert not fields[name].required_when


def test_required_when_agrees_with_the_model():
    """Constructing a static config without each `required_when=("static",)` field
    must actually fail — the annotation has to be true, not decorative."""
    base = dict(mode="static", ip="10.0.0.5", prefix=24, gateway="10.0.0.1", dns1="10.0.0.2")
    for field in renderer_spec("linux", "network"):
        if field.required_when != ("static",):
            continue
        kwargs = {k: v for k, v in base.items() if k != field.name}
        with pytest.raises(ValidationError):
            NetworkConfig(**kwargs)


def test_secrets_are_marked():
    password = {f.name: f for f in renderer_spec("windows", "password")}
    assert password["password"].secret
    assert not password["username"].secret

    executor = {f.name: f for f in renderer_spec("windows", "executor_config")}
    assert executor["agent_token"].secret
    assert not executor["vm_id"].secret


# --------------------------------------------------------------------------- #
# The advertised validators must be the real ones                             #
# --------------------------------------------------------------------------- #
def test_advertised_validators_actually_validate():
    """A caller pre-validates a batch by calling field.validate; it must be the
    same function the renderer uses, so agreeing here means agreeing at render."""
    fields = {f.name: f for f in renderer_spec("linux", "network")}
    with pytest.raises(ValidationError):
        fields["ip"].validate("999.1.1.1")
    with pytest.raises(ValidationError):
        fields["prefix"].validate(33)
    with pytest.raises(ValidationError):
        fields["mac"].validate("nope")
    assert fields["mac"].validate("00-50-56-AA-BB-CC") == "00:50:56:aa:bb:cc"


def test_hostname_validator_is_the_one_the_renderer_uses():
    field = next(f for f in renderer_spec("windows", "hostname") if f.name == "hostname")
    assert field.validate is configgen.validate_hostname_rfc
    with pytest.raises(ValidationError):
        field.validate("web_01")
    with pytest.raises(ValidationError):
        configgen.render_hostname("windows", "web_01")


def test_fieldspec_is_immutable():
    """Specs are shared, module-level descriptions; a caller must not be able to
    mutate one and affect everybody else."""
    field = renderer_spec("linux", "hostname")[0]
    with pytest.raises(Exception):
        field.name = "other"
