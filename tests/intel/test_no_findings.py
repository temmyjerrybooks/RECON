"""THE WALL: intel/ emits triage HYPOTHESES, never findings. A confirmed
vulnerability only exists after Phase 6/7 validation. This guards the boundary in
code: no module under intel/ may write to the findings table or fabricate a
finding. (Read-from is fine in prose/docstrings; we forbid WRITES.)"""
import re
from pathlib import Path

import intel

_FORBIDDEN = re.compile(r"(insert\s+into|update|delete\s+from)\s+findings", re.IGNORECASE)


def _intel_sources() -> list[Path]:
    root = Path(intel.__file__).parent
    return sorted(root.glob("*.py"))


def test_intel_never_writes_a_finding():
    offenders = []
    for path in _intel_sources():
        text = path.read_text(encoding="utf-8")
        if _FORBIDDEN.search(text):
            offenders.append(path.name)
    assert offenders == [], f"intel/ must not write findings, but these do: {offenders}"


def test_intel_exposes_no_finding_constructor():
    # The package surface is signals/triage only — nothing that mints a finding.
    names = {n.lower() for n in dir(intel)}
    assert not any("finding" in n for n in names)
