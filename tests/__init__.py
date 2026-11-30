"""Test package: test-only corridors (tests/fixtures.py) are installed once here,
so every module sees the same parser fixtures; the app never serves them."""

from tests import fixtures

fixtures.install()
