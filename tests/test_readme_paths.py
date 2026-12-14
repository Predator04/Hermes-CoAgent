"""Task 2: README endpoint table must be a subset of the /help catalog.

Every endpoint path documented in README.md's table must also appear in
routes_help.py's /help catalog. Path params are normalized (<id>, <name>, etc.)
and query strings are ignored so /help?format=json|text matches /help.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
HELP_MODULE = ROOT / "routes_help.py"


def _norm(path: str) -> str:
    path = path.split("?", 1)[0]       # drop query string
    path = path.rstrip("/")            # drop trailing slash
    return re.sub(r"<[^>]+>", "<param>", path)


def _readme_paths() -> set[str]:
    paths = set()
    row = re.compile(r"\|\s*`(?:GET|POST|PUT|DELETE|PATCH)`\s*\|\s*`([^`]+)`")
    for line in README.read_text(encoding="utf-8").splitlines():
        m = row.search(line)
        if m:
            paths.add(m.group(1))
    return paths


def _help_paths() -> set[str]:
    text = HELP_MODULE.read_text(encoding="utf-8")
    return set(re.findall(r'"path":\s*"([^"]+)"', text))


def test_readme_endpoints_all_documented_in_help():
    readme = _readme_paths()
    help_paths = {_norm(p) for p in _help_paths()}

    missing = sorted(p for p in readme if _norm(p) not in help_paths)
    assert not missing, (
        "README documents endpoints that are missing from /help (routes_help.py):\n  "
        + "\n  ".join(missing)
        + "\nAdd each to routes_help.py's features catalog."
    )


def test_readme_table_has_no_empty_paths():
    for p in _readme_paths():
        assert p.startswith("/"), f"README endpoint path must start with '/': {p!r}"
