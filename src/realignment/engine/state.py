"""True hidden game state. Nothing in this module ever reaches a player directly.

Plain dataclasses, not Pydantic: this state never crosses a serialization
boundary — players only ever see the PrivateView built in view_builder.py.
"""

from dataclasses import dataclass, field

from realignment.config import GameConfig
from realignment.models import Faction, Phase, PlayerId, PrivateEvent, PublicEvent, Role


@dataclass
class PlayerState:
    player_id: PlayerId
    role: Role
    faction: Faction                    # mutated by realignments
    alive: bool = True
    mirror_used: bool = False
    mirror_copied: Role | None = None   # active this round only; reset each night
    cleaner_charges: int = 0
    cleaner_armed: bool = False         # armed this round; reset each night


@dataclass
class GameState:
    config: GameConfig
    round_number: int = 0
    phase: Phase = Phase.NIGHT
    players: dict[PlayerId, PlayerState] = field(default_factory=dict)
    public_log: list[PublicEvent] = field(default_factory=list)
    private_log: dict[PlayerId, list[PrivateEvent]] = field(default_factory=dict)
    # Engine-only audit trail. Entries carry the "[HIDDEN]" canary so tests can
    # prove none of it ever reaches a view or the public log.
    hidden_log: list[str] = field(default_factory=list)
    # Structured ground truth of every flip, for tests. Engine-internal.
    flip_history: list[tuple[int, PlayerId]] = field(default_factory=list)

    def living(self) -> list[PlayerId]:
        return [pid for pid, ps in self.players.items() if ps.alive]
