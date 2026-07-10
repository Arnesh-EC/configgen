"""Render the pki-orchestrator agent's ``orchestrator.toml`` config file.

Unlike the hostname/network/password renderers (which emit first-boot *scripts*),
this emits the agent's own TOML config, baked onto the boot ISO so the agent can
authenticate its phone-home (see pki-orchestrator's ``config.rs``).

It carries only identity/backend/service — **not** per-template provisioning
inputs. Those live in the backend (keyed by vm_id) and are dispatched to the
agent as command params after it phones home, so the ISO never holds them.

The identity values are serialized with ``tomli_w.dumps`` rather than a string
template so a hostile value (embedded quote, newline, ``[section]`` header) stays
an inert string and cannot rewrite the agent's own ``[backend]`` config.
"""

import re
from dataclasses import dataclass

import tomli_w

from configgen.validators import ValidationError

# Identifiers that end up as bare TOML values. Kept strict so nothing exotic
# reaches the agent; the token is made safe by the serializer regardless.
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_BACKEND_URL_RE = re.compile(r"^https?://", re.IGNORECASE)
_ROLES = ("operator", "guest")


@dataclass(frozen=True)
class OrchestratorAgentConfig:
    """Inputs for one VM's ``orchestrator.toml`` (identity + backend only)."""

    vm_id: str
    agent_token: str
    backend_url: str
    role: str = "guest"
    log_level: str = "info"


def render_orchestrator_config(cfg: OrchestratorAgentConfig) -> str:
    """Render ``cfg`` to ``orchestrator.toml`` text; validates ids/url/role."""
    if not cfg.vm_id or not _ID_RE.match(cfg.vm_id):
        raise ValidationError(f"Invalid orchestrator vm_id '{cfg.vm_id}'.")
    if not cfg.agent_token:
        raise ValidationError("Orchestrator agent_token must not be empty.")
    if not _BACKEND_URL_RE.match(cfg.backend_url):
        raise ValidationError(
            f"Invalid backend_url '{cfg.backend_url}': must start with http:// or https://."
        )
    if cfg.role not in _ROLES:
        raise ValidationError(
            f"Unknown role '{cfg.role}' (expected one of: {', '.join(_ROLES)})."
        )

    doc: dict[str, object] = {
        "identity": {
            "vm_id": cfg.vm_id,
            "agent_token": cfg.agent_token,
            "role": cfg.role,
        },
        "backend": {"url": cfg.backend_url},
        "service": {"log_level": cfg.log_level},
    }
    return tomli_w.dumps(doc)
