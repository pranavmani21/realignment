"""Mirror interactions — the trickiest role. In STANDARD_ASSIGNMENT rook is the
Mirror (azure); nova=Seer, vex=Agent, mira=Cleaner, juno=Anchor, cass=Foot Soldier."""

from realignment.models import (
    AgentFlip,
    CleanerArm,
    Faction,
    MirrorCopy,
    Role,
    SeerPeek,
    SeerResult,
    VoteAction,
)
from tests.conftest import NAMES, ScriptedPlayer, make_engine


def players_with(overrides):
    players = {n: ScriptedPlayer(n) for n in NAMES}
    players.update(overrides)
    return players


def test_mirror_as_seer_peeks_the_same_night():
    engine = make_engine(players=players_with({
        "rook": ScriptedPlayer("rook", night=[
            MirrorCopy(target="nova"),   # copy the Seer...
            SeerPeek(target="vex"),      # ...then answer the second prompt
        ]),
    }))
    engine.state.round_number = 1
    engine._run_night()
    peeks = [e for e in engine.state.private_log["rook"] if isinstance(e, SeerResult)]
    assert peeks == [SeerResult(round=1, target="vex", faction=Faction.CRIMSON)]
    assert engine.state.players["rook"].mirror_used


def test_mirror_as_cleaner_wipes_without_consuming_real_charges():
    votes = {n: "cass" for n in NAMES if n != "cass"} | {"cass": "vex"}
    engine = make_engine(players=players_with({
        n: ScriptedPlayer(n, votes=[VoteAction(target=votes[n])]) for n in NAMES
    } | {
        "rook": ScriptedPlayer(
            "rook",
            night=[MirrorCopy(target="mira"), CleanerArm(arm=True)],
            votes=[VoteAction(target="cass")]),
    }))
    engine.state.round_number = 1
    engine._run_night()
    assert engine.state.players["rook"].cleaner_armed
    engine._run_vote()
    reveal = engine.state.public_log[-1]
    assert reveal.wiped is True
    assert engine.state.players["mira"].cleaner_charges == 2  # real cleaner untouched


def test_mirror_as_agent_flips_and_dedups_with_real_agent():
    engine = make_engine(players=players_with({
        "rook": ScriptedPlayer(
            "rook", night=[MirrorCopy(target="vex")],
            flips=[AgentFlip(target="cass")]),
        "vex": ScriptedPlayer("vex", flips=[AgentFlip(target="cass")]),
    }))
    engine.state.round_number = 3
    engine._run_night()
    assert engine.state.players["rook"].mirror_copied is Role.AGENT
    engine._run_realignment()
    # Both flippers picked cass: the flip applies ONCE, not twice (net zero).
    assert engine.state.flip_history == [(3, "cass")]
    assert engine.state.players["cass"].faction is Faction.AZURE


def test_mirror_as_anchor_is_immune_that_round():
    engine = make_engine(players=players_with({
        "rook": ScriptedPlayer("rook", night=[MirrorCopy(target="juno")]),
        "vex": ScriptedPlayer("vex", flips=[AgentFlip(target="rook")]),
    }))
    engine.state.round_number = 3
    engine._run_night()
    engine._run_realignment()
    assert engine.state.players["rook"].faction is Faction.AZURE  # unflipped
    assert engine.state.flip_history == []


def test_mirror_only_once_per_game():
    engine = make_engine()
    engine.state.players["rook"].mirror_used = True
    assert engine._legal_night_actions("rook") == ["pass"]


def test_mirror_copying_foot_soldier_is_a_noop():
    engine = make_engine(players=players_with({
        "rook": ScriptedPlayer("rook", night=[MirrorCopy(target="cass")]),
    }))
    engine.state.round_number = 1
    engine._run_night()
    assert engine.state.players["rook"].mirror_used          # gamble spent
    assert engine.state.players["rook"].mirror_copied is Role.FOOT_SOLDIER
    assert not any(isinstance(e, SeerResult)
                   for e in engine.state.private_log["rook"])  # no power gained
