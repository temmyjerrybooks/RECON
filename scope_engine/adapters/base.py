"""Adapter contract.

An adapter turns ONE authorization source format into a canonical ScopeRecord.
Add a new source = add a new adapter; the enforcement layer never changes.

Design note: we deliberately do NOT auto-parse the prose of a legal letter with
NLP to decide an enforcement boundary — that's too fragile for a control that
keeps you lawful. Instead the operator transcribes the letter into a structured
authorization form (a dict / YAML), and the adapter validates and normalizes it.
Bounty policies, which are already machine-readable, are parsed directly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import ScopeRecord


class ScopeAdapter(ABC):
    source_kind: str

    @abstractmethod
    def parse(self, raw) -> ScopeRecord:
        """Normalize a raw source into a canonical ScopeRecord. Raise on invalid input."""
        raise NotImplementedError
