"""Fixtures for passive-recon tests."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest

from asset_graph import AssetGraphWriter, InMemoryAssetStore

ORG = "22222222-2222-2222-2222-222222222222"
_FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def store() -> InMemoryAssetStore:
    return InMemoryAssetStore()


@pytest.fixture
def writer(store: InMemoryAssetStore) -> AssetGraphWriter:
    return AssetGraphWriter(store)


@pytest.fixture
def crtsh_records() -> list[dict[str, Any]]:
    return json.loads((_FIXTURES / "crtsh_acme.json").read_text())


@pytest.fixture
def fake_crtsh_fetch(crtsh_records) -> Callable:
    """Build a recording fake crt.sh fetcher: returns the fixture for any apex and
    records every apex it was asked to fetch (to prove zero discovered-target contact)."""

    def make(records=None):
        calls: list[str] = []

        async def fetch(apex: str):
            calls.append(apex)
            return records if records is not None else crtsh_records

        fetch.calls = calls  # type: ignore[attr-defined]
        return fetch

    return make
