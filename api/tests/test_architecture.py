"""Who may import whom. A layer uses what is below it and never what is above it.

The one that matters most: Genie reaches the shop only through the MCP tools, so it can do nothing that any other
assistant could not do too.
"""

import ast
from pathlib import Path

import pytest

import twiggy

ROOT = Path(twiggy.__file__).parent
BELOW = {
    "domain": set(),
    "settings": {"domain"},
    "limits": {"domain"},
    "db": {"domain", "settings"},
    "tokens": {"db"},
    "people": {"db", "domain"},
    "oauth": {"db", "domain", "settings", "tokens"},
    "commerce": {"db", "domain", "people", "settings", "tokens"},
    "tools": {"commerce", "db", "domain", "limits", "people", "settings", "tokens"},
    "genie": {"db", "domain", "settings", "tokens"},
    "http": {"commerce", "db", "domain", "genie", "limits", "oauth", "people", "settings", "tokens"},
    "app": {"db", "genie", "http", "settings", "tools"},
}


def imports_of(file: Path) -> set[str]:
    """The parts of twiggy that a file uses, by their first name."""
    names = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "twiggy":
            parts = node.module.split(".")
            names |= {parts[1]} if len(parts) > 1 else {alias.name for alias in node.names}
        elif isinstance(node, ast.Import):
            names |= {alias.name.split(".")[1] for alias in node.names if alias.name.startswith("twiggy.")}
    return names


@pytest.mark.parametrize("part", BELOW)
def test_nothing_reaches_upwards(part):
    files = [ROOT / f"{part}.py"] if (ROOT / f"{part}.py").exists() else list((ROOT / part).rglob("*.py"))
    assert files
    for file in files:
        assert imports_of(file) <= BELOW[part] | {part}, file.name


def test_every_part_is_in_the_picture():
    parts = {path.stem for path in ROOT.iterdir() if path.stem not in ("__init__", "__pycache__")}
    assert parts == BELOW.keys()


def test_the_rules_need_no_framework():
    """The safety rules are plain Python, so they can be read and tested on their own."""
    for file in (ROOT / "domain").glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import | ast.ImportFrom):
                module = node.names[0].name if isinstance(node, ast.Import) else node.module or ""
                assert module.split(".")[0] not in {"fastapi", "sqlalchemy", "mcp", "pydantic", "anthropic", "openai"}
