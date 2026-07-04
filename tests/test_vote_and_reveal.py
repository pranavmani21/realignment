"""Vote phase: tallies, ties, reveals, Cleaner wipes, win conditions."""

from realignment.models import (
    CleanerArm,
    CleanerWipeApplied,
    Faction,
    GameOver,
    PlayerEliminated,
    Role,
    VoteAction,
    VoteResult,
)
from tests.conftest import NAMES, ScriptedPlayer, make_engine


def scripted_votes(votes: dict[str, str]) -> dict[str, ScriptedPlayer]:
    return {n: ScriptedPlayer(n, votes=[VoteAction(target=votes[n])]) for n in NAMES}


def test_majority_banishes_and_reveals_post_flip_faction():
    players = scripted_votes({n: "cass" for n in NAMES if n != "cass"} | {"cass": "vex"})
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_vote()
    assert not engine.state.players["cass"].alive
    reveal = [e for e in engine.state.public_log if isinstance(e, PlayerEliminated)][0]
    assert reveal.player == "cass"
    assert reveal.revealed_role is Role.FOOT_SOLDIER
    assert reveal.revealed_faction is Faction.CRIMSON
    assert reveal.wiped is False


def test_tie_eliminates_nobody():
    votes = {"nova": "vex", "vex": "nova", "mira": "vex",
             "juno": "nova", "rook": "vex", "cass": "nova"}
    engine = make_engine(players=scripted_votes(votes))
    engine.state.round_number = 1
    result = engine._run_vote()
    assert result is None
    vote_event = [e for e in engine.state.public_log if isinstance(e, VoteResult)][0]
    assert vote_event.tied is True
    assert vote_event.eliminated is None
    assert all(ps.alive for ps in engine.state.players.values())


def test_self_vote_is_substituted():
    votes = {n: "cass" for n in NAMES if n != "cass"} | {"cass": "cass"}
    engine = make_engine(players=scripted_votes(votes))
    engine.state.round_number = 1
    engine._run_vote()
    vote_event = [e for e in engine.state.public_log if isinstance(e, VoteResult)][0]
    assert vote_event.votes["cass"] != "cass"
    assert any("illegal vote" in line for line in engine.state.hidden_log)


def test_armed_cleaner_wipes_the_corpse():
    players = scripted_votes({n: "cass" for n in NAMES if n != "cass"} | {"cass": "vex"})
    players["mira"] = ScriptedPlayer(
        "mira", night=[CleanerArm(arm=True)],
        votes=[VoteAction(target="cass")])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    engine._run_vote()
    reveal = [e for e in engine.state.public_log if isinstance(e, PlayerEliminated)][0]
    assert reveal.wiped is True
    assert reveal.revealed_role is None
    assert reveal.revealed_faction is None
    assert engine.state.players["mira"].cleaner_charges == 1  # charge consumed
    assert any(isinstance(e, CleanerWipeApplied)
               for e in engine.state.private_log["mira"])


def test_unarmed_cleaner_does_not_wipe():
    players = scripted_votes({n: "cass" for n in NAMES if n != "cass"} | {"cass": "vex"})
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()  # cleaner scripted to pass
    engine._run_vote()
    reveal = [e for e in engine.state.public_log if isinstance(e, PlayerEliminated)][0]
    assert reveal.wiped is False
    assert engine.state.players["mira"].cleaner_charges == 2


def test_win_when_faction_empties():
    votes = {"nova": "cass", "mira": "cass", "rook": "cass",
             "cass": "nova", "vex": "nova", "juno": "nova"}
    engine = make_engine(players=scripted_votes(votes))
    for pid in ["vex", "juno"]:  # kill two of three crimson; dead players don't vote
        engine.state.players[pid].alive = False
    engine.state.round_number = 1
    result = engine._run_vote()
    assert isinstance(result, GameOver)
    assert result.winner is Faction.AZURE
    assert set(result.survivors) == {"nova", "mira", "rook"}
