"""Prompt building — turn a PrivateView into text the LLM can act on.

Structure per call: a static system prompt (rules + persona + role card +
permission to lie) and a user prompt (rendered view + one decision instruction).
The action schema passed to Ollama does the output constraining; these prompts
do the persuading.
"""

from dataclasses import dataclass

from realignment.models import (
    CouncilStatement,
    GameOver,
    GameStarted,
    MirrorCopied,
    NightPassed,
    PlayerEliminated,
    PrivateView,
    RealignmentOccurred,
    RealignmentSkipped,
    Role,
    SeerResult,
    VoteResult,
    YouWereFlipped,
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

ROLE_CARDS = {
    Role.SEER: "Your power: once per night you secretly learn one player's CURRENT faction.",
    Role.AGENT: "Your power: when a realignment fires, YOU choose who secretly flips. "
                "Targeting yourself is legal cover.",
    Role.CLEANER: "Your power: you may arm a wipe at night; if anyone is eliminated that "
                  "day, their role and faction stay hidden from the table.",
    Role.ANCHOR: "Your power: you are immune to realignment — your faction never changes. "
                 "Nobody else knows this; a stable identity is valuable and worth hiding.",
    Role.MIRROR: "Your power: once per game, copy another living player's power for one "
                 "round. You don't know their role in advance — it's a gamble.",
    Role.FOOT_SOLDIER: "You have no power. Your weapons are words and votes — and nobody "
                       "can prove you're not something else.",
}


@dataclass(frozen=True)
class Persona:
    name: str
    traits: str


PERSONAS = [
    Persona("nova", "Earnest analyst. You reason out loud from the public record and "
                    "push the table toward evidence over vibes."),
    Persona("vex", "Paranoid and accusatory. You never admit fault, you interrogate "
                   "everyone, and you vote with conviction."),
    Persona("mira", "Calm, methodical, seemingly trustworthy. You build alliances and "
                    "quietly steer votes. People believe you — use that."),
    Persona("juno", "Blunt and impatient. Short sentences. You hate long speeches and "
                    "call out anyone who talks too much."),
    Persona("rook", "Playful chaos agent. You joke, needle people, and sometimes lie "
                    "just to watch reactions. Still, you want to win."),
    Persona("cass", "Quiet observer. You speak carefully and rarely accuse without a "
                    "stated reason. When you do accuse, people listen."),
]


def system_prompt(persona: Persona, role: Role) -> str:
    return (
        f"{RULES_BRIEF}\n\n"
        f"You are {persona.name}. Personality: {persona.traits}\n"
        f"{ROLE_CARDS[role]}\n\n"
        "Stay in character. Keep public statements to 1-3 sentences."
    )


# --- view rendering -----------------------------------------------------------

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
        case GameOver():
            return (f"GAME OVER — {event.winner.upper()} wins. "
                    f"Survivors: {', '.join(event.survivors)}.")
        case _:
            return str(event)


def render_private_event(event) -> str:
    match event:
        case SeerResult():
            return f"R{event.round}: you peeked {event.target} -> {event.faction.upper()}"
        case YouWereFlipped():
            return (f"R{event.round}: YOU WERE FLIPPED. You now serve "
                    f"{event.new_faction.upper()}.")
        case MirrorCopied():
            return f"R{event.round}: you copied {event.target} -> they are the {event.copied_role.upper()}"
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


# --- per-decision instructions --------------------------------------------------

NIGHT_INSTRUCTIONS = {
    "seer_peek": "Decide: peek one living player's faction tonight, or pass. "
                 "Don't waste peeks on players you already know.",
    "cleaner_arm": "Decide: arm a wipe for today's elimination, or pass. Wiping hides "
                   "WHOEVER dies today — including enemies whose reveal would help you.",
    "mirror_copy": "Decide: spend your once-per-game copy on a living player, or pass. "
                   "You copy whatever power they turn out to have.",
}

FLIP_INSTRUCTION = (
    "A realignment fires now and YOU choose the target. Flipping an enemy makes them "
    "secretly yours; flipping yourself is cover. Choose one living player."
)

STATEMENT_INSTRUCTION = (
    "Make your public council statement (1-3 sentences, in character). You may claim "
    "a role (truthfully or not), accuse someone, defend yourself, or sow doubt. "
    "Your true faction is secret information — announcing it helps your enemies; "
    "claim a faction only as a deliberate move, true or false. "
    "Set claimed_role/accused only if your statement actually claims or accuses."
)

VOTE_INSTRUCTION = (
    "Vote to banish one living player (not yourself). Vote for whoever most threatens "
    "your CURRENT faction."
)


def decision_messages(view: PrivateView, persona: Persona, instruction: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(persona, view.your_role)},
        {"role": "user", "content": render_view(view) + "\n\n" + instruction},
    ]
