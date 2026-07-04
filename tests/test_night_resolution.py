"""Night phase: legal action sets, seer peeks, cleaner arming, fallbacks."""

from realignment.models import (
    CleanerArm,
    Faction,
    SeerPeek,
    SeerResult,
)
from tests.conftest import ScriptedPlayer, make_engine


def test_legal_actions_per_role(engine):
    assert engine._legal_night_actions("nova") == ["seer_peek", "pass"]   # seer
    assert engine._legal_night_actions("mira") == ["cleaner_arm", "pass"]  # cleaner
    assert engine._legal_night_actions("rook") == ["mirror_copy", "pass"]  # mirror
    assert engine._legal_night_actions("cass") == ["pass"]                # foot soldier
    assert engine._legal_night_actions("juno") == ["pass"]                # anchor
    assert engine._legal_night_actions("vex") == ["pass"]                 # agent acts later


def test_seer_peek_returns_current_faction():
    players = {n: ScriptedPlayer(n) for n in
               ["nova", "vex", "mira", "juno", "rook", "cass"]}
    players["nova"] = ScriptedPlayer("nova", night=[SeerPeek(target="vex")])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    results = [e for e in engine.state.private_log["nova"] if isinstance(e, SeerResult)]
    assert results == [SeerResult(round=1, target="vex", faction=Faction.CRIMSON)]


def test_seer_result_is_private_to_seer():
    players = {n: ScriptedPlayer(n) for n in
               ["nova", "vex", "mira", "juno", "rook", "cass"]}
    players["nova"] = ScriptedPlayer("nova", night=[SeerPeek(target="vex")])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    for pid, events in engine.state.private_log.items():
        if pid != "nova":
            assert not any(isinstance(e, SeerResult) for e in events)


def test_illegal_seer_target_falls_back_to_pass():
    players = {n: ScriptedPlayer(n) for n in
               ["nova", "vex", "mira", "juno", "rook", "cass"]}
    players["nova"] = ScriptedPlayer("nova", night=[SeerPeek(target="ghost")])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    assert not any(isinstance(e, SeerResult)
                   for e in engine.state.private_log.get("nova", []))
    assert any("illegal night action" in line for line in engine.state.hidden_log)


def test_foot_soldier_cannot_use_powers():
    players = {n: ScriptedPlayer(n) for n in
               ["nova", "vex", "mira", "juno", "rook", "cass"]}
    players["cass"] = ScriptedPlayer("cass", night=[SeerPeek(target="nova")])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    assert not any(isinstance(e, SeerResult)
                   for e in engine.state.private_log.get("cass", []))


def test_cleaner_arm_sets_flag_without_consuming_charge():
    players = {n: ScriptedPlayer(n) for n in
               ["nova", "vex", "mira", "juno", "rook", "cass"]}
    players["mira"] = ScriptedPlayer("mira", night=[CleanerArm(arm=True)])
    engine = make_engine(players=players)
    engine.state.round_number = 1
    engine._run_night()
    assert engine.state.players["mira"].cleaner_armed
    assert engine.state.players["mira"].cleaner_charges == 2  # consumed only on wipe
