"""Schema-level guarantees: strict parsing and structurally leak-proof events."""

import pytest
from pydantic import TypeAdapter, ValidationError

from realignment.models import (
    NightAction,
    RealignmentOccurred,
    RealignmentSkipped,
    SeerPeek,
    StatementAction,
    VoteAction,
)

night_adapter = TypeAdapter(NightAction)


def test_night_action_discriminated_union_roundtrip():
    move = night_adapter.validate_json('{"action": "seer_peek", "target": "vex"}')
    assert isinstance(move, SeerPeek)
    assert move.target == "vex"


def test_unknown_action_rejected():
    with pytest.raises(ValidationError):
        night_adapter.validate_json('{"action": "nuke", "target": "vex"}')


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        SeerPeek.model_validate({"action": "seer_peek", "target": "vex", "faction": "azure"})


def test_statement_length_capped():
    with pytest.raises(ValidationError):
        StatementAction(statement="x" * 601)


def test_vote_requires_target():
    with pytest.raises(ValidationError):
        VoteAction.model_validate({"action": "vote"})


def test_realignment_events_have_no_leak_fields():
    """The cardinal rule, enforced by structure: the public realignment events
    physically cannot name who flipped or any faction."""
    assert set(RealignmentOccurred.model_fields) == {"event", "round"}
    assert set(RealignmentSkipped.model_fields) == {"event", "round", "next_in"}
