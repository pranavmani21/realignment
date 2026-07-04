"""Soak: hundreds of seeded random games must all terminate cleanly.

Not a balance test — just sanity that the loop never wedges, never crashes,
and that both factions can win at all.
"""

from collections import Counter

from realignment.models import GameOver
from tests.conftest import make_random_engine


def test_500_random_games_terminate():
    winners = Counter()
    rounds = []
    for seed in range(500):
        engine = make_random_engine(seed)
        result = engine.run_game()
        assert isinstance(result, GameOver)
        assert engine.state.round_number <= engine.config.max_rounds
        assert result.survivors, "somebody must survive"
        winners[result.winner] += 1
        rounds.append(engine.state.round_number)
    assert len(winners) == 2, f"one faction never wins: {winners}"
    assert 1 <= sum(rounds) / len(rounds) <= 20
