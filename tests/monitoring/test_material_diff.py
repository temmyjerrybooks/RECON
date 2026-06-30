"""Semantic-aware material-attribute comparison (pure)."""
from asset_graph import AssetKind
from monitoring import material_diff


def test_material_change_detected_for_kind():
    d = material_diff(AssetKind.SERVICE, {"banner": "nginx/1.24"}, {"banner": "nginx/1.27"})
    assert d == {"banner": ("nginx/1.24", "nginx/1.27")}


def test_volatile_keys_are_ignored():
    # crtsh_id / timestamps are not material for a service -> no change reported.
    d = material_diff(
        AssetKind.SERVICE,
        {"banner": "nginx/1.24", "crtsh_id": 111, "not_after": "2026-01-01"},
        {"banner": "nginx/1.24", "crtsh_id": 222, "not_after": "2027-01-01"},
    )
    assert d == {}


def test_kind_without_material_attrs_never_changes():
    # CT discovery only sets volatile attrs on subdomains -> never a CHANGED.
    d = material_diff(
        AssetKind.SUBDOMAIN,
        {"issuer": "LE", "crtsh_id": 1},
        {"issuer": "DigiCert", "crtsh_id": 2},
    )
    assert d == {}


def test_new_observation_missing_key_is_not_a_change():
    d = material_diff(AssetKind.SERVICE, {"banner": "nginx/1.24"}, {"product": "nginx"})
    assert d == {}  # the new obs didn't assert 'banner', so no banner change
