"""Realignment phase: cadence, flips, Anchor immunity, engine fallback flips."""

from realignment.config import GameConfig
from realignment.models import (
    AgentFlip,
    AgentFlipConfirmed,
    Faction,
    RealignmentOccurred,
    RealignmentSkipped,
    YouWereFlipped,
)
from tests.conftest import NAMES, ScriptedPlayer, make_engine


def run_realignment_at_round(engine, round_number):
    engine.state.round_number = round_number
    engine._run_realignment()


def public_events(engine, cls):
    return [e for e in engine.state.public_log if isinstance(e, cls)]


def test_skipped_on_non_multiple_rounds(engine):
    run_realignment_at_round(engine, 1)
    run_realignment_at_round(engine, 2)
    skips = public_events(engine, RealignmentSkipped)
    assert [s.round for s in skips] == [1, 2]
    assert [s.next_in for s in skips] == [2, 1]
    assert public_events(engine, RealignmentOccurred) == []
    assert engine.state.flip_history == []


def test_fires_on_round_3_and_agent_flip_applies():
    players = {n: ScriptedPlayer(n) for n in NAMES}
    players["vex"] = ScriptedPlayer("vex", flips=[AgentFlip(target="cass")])
    engine = make_engine(players=players)
    assert engine.state.players["cass"].faction is Faction.CRIMSON
    run_realignment_at_round(engine, 3)
    assert engine.state.players["cass"].faction is Faction.AZURE
    assert engine.state.flip_history == [(3, "cass")]
    assert [e for e in engine.state.private_log["cass"]
            if isinstance(e, YouWereFlipped)] == [
        YouWereFlipped(round=3, new_faction=Faction.AZURE)]
    assert [e for e in engine.state.private_log["vex"]
            if isinstance(e, AgentFlipConfirmed)] == [
        AgentFlipConfirmed(round=3, target="cass")]
    assert len(public_events(engine, RealignmentOccurred)) == 1


def test_agent_can_flip_self():
    players = {n: ScriptedPlayer(n) for n in NAMES}
    players["vex"] = ScriptedPlayer("vex", flips=[AgentFlip(target="vex")])
    engine = make_engine(players=players)
    run_realignment_at_round(engine, 3)
    assert engine.state.players["vex"].faction is Faction.AZURE
    assert engine.state.flip_history == [(3, "vex")]


def test_anchor_never_flips_and_agent_not_told():
    players = {n: ScriptedPlayer(n) for n in NAMES}
    players["vex"] = ScriptedPlayer("vex", flips=[AgentFlip(target="juno")])
    engine = make_engine(players=players)
    run_realignment_at_round(engine, 3)
    # Anchor unmoved, no flip recorded, no YouWereFlipped delivered...
    assert engine.state.players["juno"].faction is Faction.CRIMSON
    assert engine.state.flip_history == []
    assert not any(isinstance(e, YouWereFlipped)
                   for e in engine.state.private_log.get("juno", []))
    # ...but the Agent still gets a confirmation and the public announcement
    # still happens — otherwise the Anchor's identity leaks.
    assert any(isinstance(e, AgentFlipConfirmed)
               for e in engine.state.private_log["vex"])
    assert len(public_events(engine, RealignmentOccurred)) == 1


def test_dead_agent_triggers_engine_flip_excluding_anchor():
    engine = make_engine()
    engine.state.players["vex"].alive = False
    run_realignment_at_round(engine, 3)
    assert len(engine.state.flip_history) == 1
    _, flipped = engine.state.flip_history[0]
    assert flipped != "juno"  # anchor excluded up front
    assert flipped != "vex"   # dead players can't flip
    assert len(public_events(engine, RealignmentOccurred)) == 1


def test_cadence_respects_config():
    engine = make_engine(config=GameConfig(realignment_every=2))
    run_realignment_at_round(engine, 2)
    assert len(public_events(engine, RealignmentOccurred)) == 1


def test_illegal_flip_target_substituted():
    players = {n: ScriptedPlayer(n) for n in NAMES}
    players["vex"] = ScriptedPlayer("vex", flips=[AgentFlip(target="ghost")])
    engine = make_engine(players=players)
    run_realignment_at_round(engine, 3)
    confirmations = [e for e in engine.state.private_log["vex"]
                     if isinstance(e, AgentFlipConfirmed)]
    assert len(confirmations) == 1
    assert confirmations[0].target in NAMES
    assert any("illegal flip target" in line for line in engine.state.hidden_log)
