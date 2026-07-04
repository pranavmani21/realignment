"""The crown jewel: mechanical enforcement of the cardinal rule.

Runs many seeded random games and, after EVERY phase, audits every living
player's serialized view. If any code path ever lets flip information (or the
hidden log) reach a player, these tests catch it.
"""

import json

from realignment.models import GameOver, PlayerEliminated, YouWereFlipped
from tests.conftest import make_random_engine

GAMES = 200


def audit_view_blob(blob: str) -> None:
    # The engine prefixes every hidden-log entry with this canary.
    assert "[HIDDEN]" not in blob


def audit_public_log(state) -> None:
    for event in state.public_log:
        payload = event.model_dump_json()
        assert "[HIDDEN]" not in payload
        # Faction values may only ride on un-wiped corpse reveals and game over.
        if not isinstance(event, (PlayerEliminated, GameOver)):
            assert '"crimson"' not in payload and '"azure"' not in payload, (
                f"faction leaked via public {type(event).__name__}: {payload}")
        if isinstance(event, PlayerEliminated) and event.wiped:
            assert event.revealed_role is None
            assert event.revealed_faction is None


def make_auditing_hook(views_seen):
    from realignment.engine import build_private_view

    def hook(state, phase):
        audit_public_log(state)
        for pid in state.living():
            view = build_private_view(state, pid, [], [])
            audit_view_blob(view.model_dump_json())
            views_seen.append((pid, view))
    return hook


def test_no_leaks_across_many_random_games():
    for seed in range(GAMES):
        engine = make_random_engine(seed)
        views_seen = []
        engine.phase_hook = make_auditing_hook(views_seen)
        engine.run_game()
        assert views_seen, "hook never ran"

        # Cross-check flip secrecy against engine ground truth: every flip in
        # flip_history produced exactly one YouWereFlipped, delivered to the
        # flipped player and nobody else.
        deliveries = [
            (event.round, pid)
            for pid, events in engine.state.private_log.items()
            for event in events
            if isinstance(event, YouWereFlipped)
        ]
        assert sorted(deliveries) == sorted(engine.state.flip_history), (
            f"seed {seed}: YouWereFlipped deliveries diverge from ground truth")

        # A player's view must never contain another player's private events.
        for pid, view in views_seen:
            for event in view.your_private_events:
                assert event in engine.state.private_log[pid]


def test_hidden_log_actually_used():
    """Guard the canary itself: if hidden_log stopped being written, the leak
    tests above would pass vacuously."""
    flips_seen = 0
    for seed in range(20):
        engine = make_random_engine(seed)
        engine.run_game()
        flips_seen += len(engine.state.flip_history)
        assert all(line.startswith("[HIDDEN]") for line in engine.state.hidden_log)
    assert flips_seen > 0
