"""Shared fixtures and the golden-file helper.

Golden files pin the exact text of every generated script. They are the only
thing standing between a well-meaning template edit and a first-boot script that
silently stops configuring something — the generated scripts are executed on a
machine nobody is watching, so a diff in CI is the last chance to notice.

Regenerate after an intentional change with:

    UPDATE_GOLDEN=1 uv run pytest

and read the resulting diff before committing it.
"""

import os
from pathlib import Path

import pytest

GOLDEN_DIR = Path(__file__).parent / "golden"


@pytest.fixture(scope="session")
def golden():
    """Return an ``assert_matches(name, text)`` callable."""

    def assert_matches(name: str, text: str) -> None:
        path = GOLDEN_DIR / name
        if os.environ.get("UPDATE_GOLDEN"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return
        assert path.exists(), (
            f"Missing golden file {path}. Create it with UPDATE_GOLDEN=1 uv run pytest."
        )
        expected = path.read_text(encoding="utf-8")
        assert text == expected, (
            f"Rendered output differs from {name}. If the change is intentional, "
            "regenerate with UPDATE_GOLDEN=1 uv run pytest and review the diff."
        )

    return assert_matches
