"""Finding lifecycle transitions."""
from risk import can_transition, next_states


def test_valid_forward_transitions():
    assert can_transition("validated", "reported")
    assert can_transition("reported", "resolved")
    assert can_transition("open", "triaged")
    assert can_transition("triaged", "validated")


def test_regression_reopen_is_allowed():
    assert can_transition("resolved", "validated")


def test_illegal_transitions_rejected():
    assert not can_transition("resolved", "open")
    assert not can_transition("open", "reported")  # must be validated first
    assert not can_transition("validated", "open")
    assert not can_transition("reported", "open")


def test_same_state_is_not_a_transition():
    assert not can_transition("validated", "validated")


def test_unknown_states_rejected():
    assert not can_transition("bogus", "reported")
    assert not can_transition("validated", "bogus")


def test_next_states_listing():
    assert next_states("validated") == ["reported", "resolved", "triaged"]
    assert next_states("resolved") == ["validated"]
    assert next_states("bogus") == []
