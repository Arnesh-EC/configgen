"""Hostile-input tests for the shared quoting helpers.

These two functions are the injection boundary of the whole library: everything
an operator types ends up inside a generated script through one of them. The
tests below are deliberately adversarial, and the round-trip tests actually
shell out to `bash` and `pwsh` so the contract is verified against the real
parsers rather than against our belief about them.
"""

import shutil
import subprocess

import pytest

from configgen.quoting import ps_literal, sh_literal

# Values chosen to break a naive implementation: quote characters, shell and
# PowerShell metacharacters, comment introducers, statement separators,
# subexpression syntax, backticks, newlines and non-ASCII.
HOSTILE = [
    "",
    "plain",
    "with space",
    "it's",
    "''",
    "'; whoami; '",
    '"; whoami; "',
    "$(whoami)",
    "`whoami`",
    "$env:USERNAME",
    "${IFS}",
    "a\\b",
    "back\\\\slash",
    "trailing\\",
    "percent%20",
    "semi;colon",
    "pipe|char",
    "amp&and",
    "gt>lt<",
    "hash#comment",
    "new\nline",
    "tab\there",
    "star*glob?",
    "paren(s)",
    "brace{s}",
    "bracket[s]",
    "at@sign",
    "caret^up",
    "tilde~home",
    "emoji-\U0001f512",
    "accent-café",
    "quote-’right",
    "quote-‘left",
    "quote-‚low",
    "quote-‛reversed",
    "all-‘’‚‛'-quotes",
    "mixed '’ pair",
]


# --------------------------------------------------------------------------- #
# Structural properties                                                       #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", HOSTILE)
def test_sh_literal_is_wrapped_and_balanced(value):
    out = sh_literal(value)
    assert out.startswith("'") and out.endswith("'")
    # Every apostrophe in the payload is emitted as the '\'' idiom, so the only
    # bare quotes are the ones this function put there.
    assert out.count("'") == value.count("'") * 3 + 2


@pytest.mark.parametrize("value", HOSTILE)
def test_ps_literal_is_wrapped(value):
    out = ps_literal(value)
    assert out.startswith("'") and out.endswith("'")


@pytest.mark.parametrize("value", HOSTILE)
def test_ps_literal_doubles_every_quote_variant(value):
    """Each of PowerShell's five quote code points must appear an even number of
    times in the payload — that is what makes them escapes rather than
    terminators."""
    body = ps_literal(value)[1:-1]
    for quote in ("'", "‘", "’", "‚", "‛"):
        assert body.count(quote) == value.count(quote) * 2


def test_non_string_input_is_coerced():
    assert sh_literal(42) == "'42'"
    assert ps_literal(42) == "'42'"
    assert sh_literal(None) == "'None'"


def test_helpers_never_raise():
    """Both are total functions — a renderer must not blow up mid-script."""
    for value in HOSTILE:
        sh_literal(value)
        ps_literal(value)


# --------------------------------------------------------------------------- #
# Round-trips against the real parsers                                        #
# --------------------------------------------------------------------------- #
def _codepoints(value: str) -> str:
    return ",".join(str(ord(c)) for c in value)


def _utf16_units(value: str) -> str:
    """The same string as PowerShell sees it.

    .NET strings are UTF-16, so `[char[]]$v` splits an astral-plane character
    (e.g. U+1F512) into its surrogate pair. That is a property of the comparison,
    not of the quoting — encode the expectation the same way.
    """
    raw = value.encode("utf-16-le")
    units = int.from_bytes  # local alias for readability
    return ",".join(
        str(units(raw[i : i + 2], "little")) for i in range(0, len(raw), 2)
    )


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
@pytest.mark.parametrize("value", HOSTILE)
def test_sh_literal_round_trips_through_bash(value):
    """The literal must evaluate back to the exact original string, and must not
    execute anything: a successful injection would make `whoami` run and change
    the output."""
    script = (
        "set -euo pipefail\n"
        f"v={sh_literal(value)}\n"
        # printf %d over each char, so the comparison is on code points and no
        # encoding/trailing-newline ambiguity can mask a mismatch.
        'python3 -c "import sys;print(\',\'.join(str(ord(c)) for c in sys.argv[1]))" "$v"\n'
    )
    out = subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, timeout=30
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == _codepoints(value)


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh not available")
@pytest.mark.parametrize("value", HOSTILE)
def test_ps_literal_round_trips_through_pwsh(value):
    """Regression lock on the Unicode-quote injection.

    Before the shared module, `_ps_literal` escaped only U+0027, so a value
    containing U+2019 terminated the literal early and the remainder of the
    value was parsed as PowerShell code — either a ParserError or, for a payload
    that closes cleanly, silent execution of the injected statements.
    """
    script = (
        "$ErrorActionPreference = 'Stop'\n"
        f"$v = {ps_literal(value)}\n"
        "Write-Output (([int[]][char[]]$v) -join ',')\n"
    )
    out = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == _utf16_units(value)


@pytest.mark.skipif(shutil.which("pwsh") is None, reason="pwsh not available")
def test_ps_literal_blocks_unicode_quote_injection():
    """The concrete attack, asserted end to end: the injected statement must not
    run and the payload must survive verbatim.

    Against the pre-0.4.0 helper this payload printed PWNED and left $v two
    characters long — a working injection, not merely a parse failure.
    """
    payload = "pw’; Write-Output PWNED; $x=‘"
    script = (
        f"$v = {ps_literal(payload)}\n"
        "Write-Output \"LEN=$($v.Length)\"\n"
    )
    out = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert "PWNED" not in out.stdout
    assert out.stdout.strip() == f"LEN={len(payload)}"
