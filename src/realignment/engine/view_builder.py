"""The single choke point where a player's view of the game is built.

Every byte a player ever learns passes through this function. Auditing the game
for information leaks reduces to auditing these few lines: the full public log,
the player's OWN private events, their OWN current role/faction — nothing else.
"""

from realignment.models import PlayerId, PrivateView

from .state import GameState


def build_private_view(
    state: GameState,
    player_id: PlayerId,
    legal_actions: list[str],
    notes: list[str] | None = None,
) -> PrivateView:
    ps = state.players[player_id]
    return PrivateView(
        you=player_id,
        your_role=ps.role,
        your_faction=ps.faction,
        round_number=state.round_number,
        phase=state.phase,
        living_players=state.living(),
        public_log=list(state.public_log),
        your_private_events=list(state.private_log.get(player_id, [])),
        legal_actions=list(legal_actions),
        notes=list(notes or []),
    )
