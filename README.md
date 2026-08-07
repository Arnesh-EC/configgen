# configgen

Generate per-VM first-boot configuration scripts for Linux (bash) and Windows Server
(PowerShell). Depends only on `tomli-w` (for injection-safe TOML serialization).

Values are validated at generation time and baked into the emitted script, which is later
packed into a config ISO (see `isokit`) and run once on first boot of a deployed VM.

The render functions are pure — inputs in, script string out. No filesystem, network or
subprocess access, and no module state, so they are safe to call at any concurrency.
Validators raise `ValidationError`. CLI concerns (argparse, printing) live in the caller.

## What it renders

| Function | Linux | Windows |
|---|---|---|
| `render_hostname(platform, hostname, netbios_name=None)` | `hostnamectl` + `/etc/hosts` | `Rename-Computer` with a registry fallback |
| `render_network(platform, cfg, backend=None)` | systemd-networkd, netplan or NetworkManager | `New-NetIPAddress` / DHCP |
| `render_password(platform, username, password)` | `chpasswd` | `Set-LocalUser` |
| `render_executor_config(cfg)` | — | the agent's `executor.toml` (platform-independent) |
| `render_executor_install(platform, cfg=None)` | *not implemented* | installs + registers the agent service |

It does **not** render AD DS, AD CS or IIS role installs. Those run as executor steps
dispatched by the backend after the agent phones home, not as first-boot scripts.

## Introspecting the renderers

`renderer_spec(platform, kind)` returns the input fields for a renderer — name,
requiredness, default, choices and the actual validator — so a caller can drive a form or
validate a bulk import without hand-copying the field list:

```python
for field in configgen.renderer_spec("linux", "network"):
    if field.required and field.name not in row:
        reject(f"row {i}: missing {field.name}")
    elif field.name in row and field.validate:
        field.validate(row[field.name])       # raises ValidationError
```

`renderer_kinds()` lists the valid `kind` values.

## Notes for callers

- **The config ISO is not a secret store.** `render_password` bakes the password in as
  plaintext, and `render_executor_config` bakes the agent's bearer token. Detach and
  delete the disc once first boot completes.
- **`backend` is a property of the golden image, not the request.** A Linux VM configured
  with the wrong network backend clones fine and then never appears on the network.
- **NetBIOS names truncate at 15 characters.** Windows derives one from the hostname by
  truncation, so `…-web01` and `…-web02` can collide inside one batch. Pass an explicit
  `netbios_name` when the names are generated.
- **`ValidationError` carries `field` and `code`** for per-row failure reporting.
  `str(exc)` is still just the message.

## Development

```sh
uv sync
uv run pytest
```

Golden files under `tests/golden/` pin the exact text of every generated script. After an
intentional template change, regenerate and review the diff:

```sh
UPDATE_GOLDEN=1 uv run pytest
```

The test suite feeds every generated script to real `bash -n` and the real PowerShell
parser, and round-trips the quoting helpers through `bash` and `pwsh`. Those tests skip
automatically where the interpreter is absent, so run them somewhere both exist before
tagging.

## Consumers

- `PQC-Playground` (backend) — pinned by tag.
- `VM-Setup-Scripts` — consumes it as a git submodule.

Both pin a tag; see `CHANGELOG.md` before bumping.
