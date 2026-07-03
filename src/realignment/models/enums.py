"""Core vocabulary shared by every layer.

StrEnum members serialize as plain strings ("crimson"), which keeps JSON payloads
readable for LLMs and humans alike.
"""

from enum import StrEnum

# Players are identified by short lowercase names ("nova", "vex"). LLMs handle
# names far better than numeric ids.
PlayerId = str


class Faction(StrEnum):
    CRIMSON = "crimson"
    AZURE = "azure"


class Role(StrEnum):
    SEER = "seer"                # once per round, learns one player's current faction
    AGENT = "agent"              # during a realignment, flips one player (may self-target)
    CLEANER = "cleaner"          # may wipe an eliminated player's reveal
    ANCHOR = "anchor"            # immune to realignment; knows it; nobody else does
    MIRROR = "mirror"            # once per game, copies another player's power for a round
    FOOT_SOLDIER = "foot_soldier"  # no power; pure social play


class Phase(StrEnum):
    NIGHT = "night"
    REALIGNMENT = "realignment"
    COUNCIL = "council"
    VOTE = "vote"
