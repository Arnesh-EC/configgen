# configgen

Generate per-VM first-boot configuration scripts — hostname and network — for Linux
(shell) and Windows Server (PowerShell). Zero third-party dependencies (stdlib only).

Values are validated at generation time and baked into the emitted script, which is later
packed into a config ISO (see `isokit`) and run once on first boot of a deployed VM.

Consumed as a git submodule by the `VM-Setup-Scripts` superproject. Install editable for
local dev: `uv pip install -e .`

> The render functions are pure (input → script string); validators raise `ValidationError`.
> CLI concerns (argparse, printing) live in the superproject's `cli/`, not here.
