# Changelog

## 0.4.0

Additive across the board: every existing call signature still works and produces
functionally equivalent scripts. The generated text has changed in places (see
"Generated output" below), so consumers that diff scripts rather than run them
should look before bumping.

### Security

- **Fixed a PowerShell code-injection in `_ps_literal`.** PowerShell treats five
  code points as single-quote delimiters (U+0027 plus U+2018, U+2019, U+201A,
  U+201B), and the helper escaped only the ASCII one. A value containing a
  typographic apostrophe — plausible in a pasted password — terminated the
  literal early and the remainder was parsed as code. Verified as a working
  injection against `pwsh` 7, not merely a parse error. All five are now escaped
  by doubling, which round-trips exactly.

### Added

- `configgen.quoting` — `ps_literal` / `sh_literal`, previously duplicated
  verbatim in all six renderer modules and untested.
- `renderer_spec(platform, kind)` and `renderer_kinds()` — machine-readable
  description of every renderer's inputs (name, requiredness, default, choices,
  validator, secret flag), so consumers stop hand-mirroring the field lists.
- `render_executor_install(platform, cfg=None)` — the agent install step, which
  had been a static hand-written asset in PQC-Playground. The default rendering
  is byte-for-byte identical to that asset. Linux raises `NotImplementedError`;
  the agent is Windows-only.
- `ValidationError.field` and `.code` for per-row failure reporting. `str(exc)`
  is unchanged.
- Linux network backends: `render_network("linux", cfg, backend=...)` supports
  `systemd-networkd` (default, unchanged), `netplan` and `networkmanager`.
- Explicit NIC selection: `NetworkConfig.interface` and `NetworkConfig.mac`. On
  Windows an explicitly named adapter no longer has to be `Up` at first boot.
- `netbios_name` override on `render_hostname`, so generated names that collide
  under 15-character truncation can be disambiguated.
- Validators `validate_netbios_name`, `validate_interface`, `validate_mac`.
- A real test suite: 422 tests covering all seven renderers, all validators,
  `NetworkConfig`, the schema, and golden snapshots of every generated script.
  Generated scripts are syntax-checked with real `bash -n` and the real
  PowerShell parser; the quoting helpers are round-tripped through `bash` and
  `pwsh`. Previously only `render_executor_config` was tested.

### Changed

- `pytest` is declared in `[dependency-groups] dev` and `pythonpath = ["src"]` is
  set, so `uv run pytest` works from a clean checkout. It previously failed and
  the workaround was documented in a test docstring.
- Windows hostname script calls `Rename-Computer` with the NetBIOS name rather
  than the full DNS hostname. `Rename-Computer` rejects names longer than 15
  characters outright, so every long hostname previously fell through to the
  registry path.

### Generated output

Unchanged for Windows hostname/password and Windows network when no new option
is used, apart from the `Rename-Computer` fix above. Linux network scripts gained
two config variables (`want_iface`, `want_mac`) and a restructured
interface-selection block; the systemd-networkd file they write is unchanged.

### Documentation

- README rewritten: covers the password renderers (added in `3962eb5` and never
  documented), both consumers, the schema API, and the golden-file workflow.

## 0.3.0

- Renamed orchestrator symbols to executor; retargeted docs at pki-executor.

## 0.2.0

- Added password renderers for both platforms.

## 0.1.0

- Initial release: hostname and network renderers, validators, `executor.toml`.
