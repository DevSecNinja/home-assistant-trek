"""Repository tooling pins that must stay in step."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_mise_ruff_matches_dev_dependency() -> None:
    """The shared lint workflow's ruff (.mise.toml) matches the uv dev group's."""
    mise = tomllib.loads((ROOT / ".mise.toml").read_text())["tools"]["ruff"]
    dev = tomllib.loads((ROOT / "pyproject.toml").read_text())["dependency-groups"]
    pins = [m[1] for d in dev["dev"] if (m := re.fullmatch(r"ruff==(\S+)", d))]
    assert pins == [mise]
