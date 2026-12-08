"""Smoke test: the package installs and imports."""

import soundstage_games


def test_package_has_version():
    assert soundstage_games.__version__ == "0.1.0"
