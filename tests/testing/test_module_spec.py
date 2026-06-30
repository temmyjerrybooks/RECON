"""Module-construction hard limits (§1.C): footholds must be removable, and
self-propagation is not even representable."""
import pytest

from testing import Capability, ModuleSpec, TestIntensity


def test_persistence_module_must_declare_cleanup():
    # A module that establishes persistence without a removal path is refused.
    with pytest.raises(ValueError, match="removable"):
        ModuleSpec(
            name="foothold",
            source="x",
            test_type="web_owasp",
            intensity=TestIntensity.INTRUSIVE,
            capabilities=frozenset({Capability.PERSISTENCE}),
            requires_cleanup=False,
        )


def test_lateral_movement_module_must_declare_cleanup():
    with pytest.raises(ValueError, match="removable"):
        ModuleSpec(
            name="pivot",
            source="x",
            test_type="web_owasp",
            intensity=TestIntensity.INTRUSIVE,
            capabilities=frozenset({Capability.LATERAL_MOVEMENT}),
        )


def test_persistence_with_cleanup_is_allowed():
    spec = ModuleSpec(
        name="foothold",
        source="x",
        test_type="web_owasp",
        intensity=TestIntensity.INTRUSIVE,
        capabilities=frozenset({Capability.PERSISTENCE}),
        requires_cleanup=True,
    )
    assert spec.requires_cleanup is True


def test_no_self_propagation_capability_exists():
    # Worm/self-spreading behaviour is a hard 'no' — there is no capability for it,
    # so it cannot be requested or granted anywhere in the model.
    names = {c.value.lower() for c in Capability} | {c.name.lower() for c in Capability}
    for banned in ("propagat", "worm", "spread", "self_replicat", "replicat"):
        assert not any(banned in n for n in names), f"capability resembling {banned!r} must not exist"
