"""Executor-agent install step for Linux — not yet implemented.

The pki-executor agent ships as a Windows service today, so there is no Linux
install step to render. This module exists so the platform dispatch table has an
entry for every platform rather than a ``KeyError``, and so the gap is a named,
greppable ``NotImplementedError`` instead of a missing feature someone discovers
at first boot.

Implementing it means deciding the Linux packaging story first: a systemd unit
plus a binary under ``/usr/local/bin``, config at ``/etc/pki-executor/config.toml``
with 0600 root ownership, and a matching ``default_path`` in the agent's
``config.rs``. Until the agent has a Linux build, a Linux VM clones and takes its
hostname/network/password configuration but supports no post-boot steps.
"""


def render(cfg=None) -> str:
    """Always raises: there is no Linux build of the executor agent yet."""
    raise NotImplementedError(
        "configgen has no Linux executor-install renderer: the pki-executor agent "
        "is Windows-only. A Linux VM can be cloned and configured (hostname, "
        "network, password) but cannot run dispatched post-boot steps."
    )
