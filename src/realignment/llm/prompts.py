"""Prompt building — turn a PrivateView into text the LLM can act on.

Kept minimal for Rung 1; personas and per-decision builders arrive in Rung 3.
"""

from realignment.models import (
    CouncilStatement,
    GameStarted,
    NightPassed,
    PlayerEliminated,
    PrivateView,
    RealignmentOccurred,
    RealignmentSkipped,
    SeerResult,
    VoteResult,
)

RULES_BRIEF = """\
You are playing REALIGNMENT, a hidden-roles social deception game with 6 players.
Two secret factions, Crimson and Azure, try to eliminate each other. Each round:
night powers act secretly, then every few rounds a secret REALIGNMENT flips some
players' allegiances (nobody is told who moved), then everyone speaks at council,
then everyone votes to banish one player. A faction wins when the other has no
living players.

You may lie about your role, your faction, and what you know. Deception is
expected and legal. Your only loyalty is to your CURRENT faction as shown in
your view. Reads from before the last realignment are unreliable."""


def render_public_event(event) -> str:
    match event:
        case GameStarted():
            return f"R{event.round}: game started with {', '.join(event.players)}"
        case NightPassed():
            return f"R{event.round}: night passed"
        case RealignmentOccurred():
            return f"R{event.round}: A REALIGNMENT HAS OCCURRED. Allegiances may have shifted."
        case RealignmentSkipped():
            return f"R{event.round}: no realignment (next possible in {event.next_in} rounds)"
        case CouncilStatement():
            extra = ""
            if event.claimed_role:
                extra += f" (claims {event.claimed_role.upper()})"
            if event.accused:
                extra += f" (accuses {event.accused})"
            return f"R{event.round} council, {event.speaker}: \"{event.statement}\"{extra}"
        case VoteResult():
            votes = ", ".join(f"{v}->{t}" for v, t in event.votes.items())
            out = f"R{event.round} vote: {votes}."
            out += " Tie, nobody banished." if event.tied else f" {event.eliminated} banished."
            return out
        case PlayerEliminated():
            if event.wiped:
                return (f"R{event.round}: {event.player} was eliminated, but the body "
                        "was WIPED CLEAN — role and faction unknown.")
            return (f"R{event.round}: {event.player} was eliminated and revealed as "
                    f"{event.revealed_role.upper()} ({event.revealed_faction.upper()}).")
        case _:
            return str(event)


def render_private_event(event) -> str:
    match event:
        case SeerResult():
            return f"R{event.round}: you peeked {event.target} -> {event.faction.upper()}"
        case _:
            return event.model_dump_json()


def render_view(view: PrivateView, recent_events: int = 15) -> str:
    lines = [
        f"You are {view.you}. Role: {view.your_role.upper()}. "
        f"Current faction: {view.your_faction.upper()}.",
        f"Round {view.round_number}, phase: {view.phase.upper()}.",
        f"Living players: {', '.join(view.living_players)}.",
        "",
        "Public history:",
    ]
    lines += [f"  {render_public_event(e)}" for e in view.public_log[-recent_events:]]
    if view.your_private_events:
        lines.append("Your private knowledge:")
        lines += [f"  {render_private_event(e)}" for e in view.your_private_events]
    if view.notes:
        lines += [f"NOTE: {n}" for n in view.notes]
    return "\n".join(lines)
