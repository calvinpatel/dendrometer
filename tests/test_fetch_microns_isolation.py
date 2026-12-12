"""caveclient and cloud-volume belongs to the fetch script alone (SPEC_V2 §8, D18).

These tests read files as text. They import neither caveclient nor the
script, so they run in CI and never touch the network.
"""

import ast
import re
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "fetch_microns.py"
LOCK = REPO / "scripts" / "fetch_microns.py.lock"

HEADER = re.compile(r"(?m)^# /// script\n((?:#(?: .*)?\n)+)# ///$")


def script_header(path: Path) -> dict:
    """The inline `# /// script` block of a file, parsed as TOML."""
    match = HEADER.search(path.read_text())
    assert match, f"{path.name} has no inline script header"
    body = "".join(
        line[2:] or "\n" for line in match.group(1).splitlines(keepends=True)
    )
    return tomllib.loads(body)


def imported_modules(path: Path) -> set[str]:
    """Top-level names of every absolute import in a file."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            found.add(node.module.split(".")[0])
    return found


def test_header_pins_its_dependencies_exactly():
    header = script_header(SCRIPT)
    assert header["dependencies"] == ["caveclient==8.3.0", "cloud-volume==12.16.2"]


def test_lockfile_matches_header():
    pinned = dict(dep.split("==") for dep in script_header(SCRIPT)["dependencies"])
    lock = tomllib.loads(LOCK.read_text())
    locked = {p["name"]: p["version"] for p in lock["package"]}
    assert {name: locked.get(name) for name in pinned} == pinned


def test_script_imports_nothing_from_dendrometer():
    assert "dendrometer" not in imported_modules(SCRIPT)


def test_only_the_fetch_script_imports_caveclient():
    offenders = [
        str(path.relative_to(REPO))
        for folder in ("src", "api", "scripts", "tests")
        for path in sorted((REPO / folder).rglob("*.py"))
        if path != SCRIPT and "caveclient" in imported_modules(path)
    ]
    assert offenders == []


def test_project_does_not_depend_on_the_scripts_packages():
    for name in ("caveclient", "cloud-volume"):
        assert name not in (REPO / "pyproject.toml").read_text()
        assert name not in (REPO / "uv.lock").read_text()