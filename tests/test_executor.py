"""Tests for the orchestrator.toml renderer.

Run with ``python -m pytest`` from the repo root (needs ``src`` importable, e.g.
``PYTHONPATH=src`` or an editable install).
"""

import tomllib

import pytest

from configgen import (
    OrchestratorAgentConfig,
    ValidationError,
    render_orchestrator_config,
)


def _base(**overrides):
    kwargs = dict(
        vm_id="a1b2c3d4e5f6",
        agent_token="tok-abc_123",
        backend_url="http://10.20.0.1:8000",
        role="guest",
    )
    kwargs.update(overrides)
    return OrchestratorAgentConfig(**kwargs)


def test_round_trip():
    parsed = tomllib.loads(render_orchestrator_config(_base()))
    assert parsed["identity"] == {
        "vm_id": "a1b2c3d4e5f6",
        "agent_token": "tok-abc_123",
        "role": "guest",
    }
    assert parsed["backend"]["url"] == "http://10.20.0.1:8000"
    assert parsed["service"] == {"log_level": "info"}
    # No per-template config is baked onto the ISO — it's dispatched post-boot.
    assert "template" not in parsed


def test_hostile_token_stays_inert():
    """A quote/newline/[section] in the token must not rewrite the agent's config."""
    hostile = 'x"\n[backend]\nurl = "http://evil"'
    parsed = tomllib.loads(
        render_orchestrator_config(_base(agent_token=hostile))
    )
    assert parsed["identity"]["agent_token"] == hostile
    # The real [backend] is intact — the hostile one was not injected.
    assert parsed["backend"]["url"] == "http://10.20.0.1:8000"


@pytest.mark.parametrize(
    "overrides",
    [
        {"vm_id": ""},
        {"vm_id": "bad id"},
        {"agent_token": ""},
        {"backend_url": "ftp://h/"},
        {"backend_url": "10.20.0.1:8000"},
        {"role": "root"},
    ],
)
def test_validation_rejects(overrides):
    with pytest.raises(ValidationError):
        render_orchestrator_config(_base(**overrides))
