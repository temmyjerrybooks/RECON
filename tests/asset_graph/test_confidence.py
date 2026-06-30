"""Confidence + attribute merge rules."""
import pytest

from asset_graph import merge_attributes, merge_confidence, merge_source_confidences
from asset_graph.confidence import collapse_correlated


def test_no_evidence_is_zero():
    assert merge_confidence([]) == 0.0


def test_single_source_passes_through():
    assert merge_confidence([0.7]) == pytest.approx(0.7)


def test_independent_sources_corroborate():
    # noisy-OR: 1 - (1-0.6)(1-0.6) = 0.84
    assert merge_confidence([0.6, 0.6]) == pytest.approx(0.84)


def test_merged_never_below_strongest_and_bounded():
    merged = merge_confidence([0.9, 0.1, 0.3])
    assert merged >= 0.9
    assert merged <= 1.0


def test_order_independent():
    assert merge_confidence([0.2, 0.8, 0.5]) == pytest.approx(merge_confidence([0.5, 0.2, 0.8]))


def test_clamps_out_of_range_inputs():
    assert merge_confidence([1.5]) == pytest.approx(1.0)
    assert merge_confidence([-0.5, 0.4]) == pytest.approx(0.4)


def test_correlated_sources_do_not_inflate():
    # crtsh + censys share origin "ct" -> only the strongest counts (no OR-stack)
    assert merge_source_confidences({"crtsh": 0.6, "censys": 0.6}) == pytest.approx(0.6)
    # three correlated CT sources still capped at the max within the origin
    assert merge_source_confidences(
        {"crtsh": 0.6, "censys": 0.7, "certstream": 0.5}
    ) == pytest.approx(0.7)


def test_independent_origins_still_corroborate():
    # crtsh (ct) + shodan (shodan) are independent -> noisy-OR
    assert merge_source_confidences({"crtsh": 0.6, "shodan": 0.6}) == pytest.approx(0.84)
    # an unregistered source is its own origin (independent)
    assert merge_source_confidences({"crtsh": 0.6, "mystery": 0.6}) == pytest.approx(0.84)


def test_collapse_correlated_takes_max_per_origin():
    assert collapse_correlated({"crtsh": 0.6, "censys": 0.7, "shodan": 0.3}) == {
        "ct": 0.7,
        "shodan": 0.3,
    }


def test_attribute_merge_keeps_old_adds_new_newer_wins():
    existing = {"ports": [80], "tech": {"server": "nginx"}, "ttl": 300}
    incoming = {"ports": [443], "tech": {"lang": "php"}, "ttl": 60}
    out = merge_attributes(existing, incoming)
    assert out == {
        "ports": [443],  # scalar/list: newer wins
        "tech": {"server": "nginx", "lang": "php"},  # nested dicts merge
        "ttl": 60,
    }
    # inputs not mutated
    assert existing["ttl"] == 300
