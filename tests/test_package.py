"""Smoke test: the package installs and imports."""

import tomllib
from pathlib import Path

import soundstage_games

PYPROJECT = Path(__file__).parent.parent / "pyproject.toml"


def test_version_matches_pyproject():
    with PYPROJECT.open("rb") as file:
        expected = tomllib.load(file)["project"]["version"]
    assert soundstage_games.__version__ == expected
