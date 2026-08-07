"""Shell and PowerShell string-literal quoting.

Every value configgen bakes into a generated script — hostname, username,
password, IP, DNS suffix — passes through one of these two functions. They are
the boundary between operator-supplied data and executable script text, so a
defect here is a code-injection defect on a freshly provisioned server.

These lived as six verbatim copies of ``_ps_literal``/``_sh_literal`` across the
renderer modules. They are here once, and tested against hostile input, because
six copies is six chances to fix a quoting bug in five places.

Both functions are pure and total: they never raise, and every possible input
string round-trips to itself when the generated script is parsed.
"""

# PowerShell's tokenizer treats FIVE distinct code points as single-quote string
# delimiters, not just ASCII apostrophe. A value carrying any of them closes an
# ASCII-quoted literal early and turns the remainder into executable code:
#
#     $v = 'a’; Write-Output PWNED; $z=''b'
#      ->  ParserError / injected statement
#
# The escape rule is "double the quote character", and it applies uniformly to
# all five: doubling U+2019 inside an ASCII-delimited string yields one literal
# U+2019 and terminates nothing. Verified against pwsh 7 — a value containing
# all five variants round-trips to the identical code point sequence.
#
# See tests/test_quoting.py::test_ps_literal_unicode_quotes_round_trip.
_PS_QUOTE_CHARS = (
    "'",       # U+0027 APOSTROPHE
    "‘",  # LEFT SINGLE QUOTATION MARK
    "’",  # RIGHT SINGLE QUOTATION MARK
    "‚",  # SINGLE LOW-9 QUOTATION MARK
    "‛",  # SINGLE HIGH-REVERSED-9 QUOTATION MARK
)


def ps_literal(value) -> str:
    """Render ``value`` as a PowerShell single-quoted string literal.

    Single-quoted (verbatim) literals are used deliberately: PowerShell performs
    no variable expansion, no subexpression evaluation and no backtick escaping
    inside them, so ``$(...)``, ``$env:X`` and ``` ` ``` are all inert. The only
    metacharacter left is the quote itself, which is escaped by doubling.

    All five Unicode single-quote delimiters are escaped, not just ASCII ``'``.
    """
    text = str(value)
    for quote in _PS_QUOTE_CHARS:
        text = text.replace(quote, quote * 2)
    return "'" + text + "'"


def sh_literal(value) -> str:
    """Render ``value`` as a POSIX single-quoted shell literal.

    Inside POSIX single quotes every character is literal and there is no escape
    mechanism at all, so the sole hazard is the closing quote. The standard
    ``'\\''`` idiom (close, emit an escaped quote, reopen) handles it; nothing
    else — ``$``, backtick, backslash, newline, glob characters — is special.

    Unlike PowerShell, POSIX shells recognise only U+0027 as a quote character,
    so the Unicode variants need no special handling here.
    """
    return "'" + str(value).replace("'", "'\\''") + "'"
