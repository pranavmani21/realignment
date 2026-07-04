"""GameEngine — runs the four-phase round loop and enforces every rule.

Trust model: the engine never trusts the player layer. Every action is
independently legality-checked; illegal actions get a safe fallback (pass at
night, a random legal target otherwise) and the substitution is recorded in
the hidden log. A buggy bot or a mistyped human input cannot corrupt a game.

Secrecy model: flip details exist only in hidden_log/flip_history (never
serialized) and in the flipped player's own private events. Public realignment
events physically cannot carry a target — see models/events.py.
"""

import random
from collections import Counter
from typing import Callable

from realignment.config import GameConfig
from realignment.models import (
    AgentFlip,
    AgentFlipConfirmed,
    AnchorNotice,
    CleanerArm,
    CleanerWipeApplied,
    CouncilStatement,
    Faction,
    GameOver,
    GameStarted,
    MirrorCopied,
    MirrorCopy,
    NightAction,
    NightPassed,
    PassAction,
    Phase,
    PlayerEliminated,
    PlayerId,
    PrivateEvent,
    PublicEvent,
    RealignmentOccurred,
    RealignmentSkipped,
    Role,
    RoleAssigned,
    SeerPeek,
    SeerResult,
    VoteResult,
    YouWereFlipped,
)
from realignment.players.base import Player

from .state import GameState, PlayerState
from .view_builder import build_private_view

POWERED_ROLES = [Role.SEER, Role.AGENT, Role.CLEANER, Role.ANCHOR, Role.MIRROR]


def _other_faction(faction: Faction) -> Faction:
    return Faction.AZURE if faction is Faction.CRIMSON else Faction.CRIMSON


class GameEngine:
    def __init__(
        self,
        config: GameConfig,
        players: dict[PlayerId, Player],
        rng: random.Random,
    ) -> None:
        self.config = config
        self.players = players
        self.rng = rng
        self.state = GameState(config=config)
        # Test hook, called after each phase with (state, phase). Never used in play.
        self.phase_hook: Callable[[GameState, Phase], None] | None = None

    # --- setup -----------------------------------------------------------

    def setup(
        self,
        assignment: dict[PlayerId, tuple[Role, Faction]] | None = None,
    ) -> None:
        """Deal roles and factions. Tests may pass a fixed assignment."""
        ids = list(self.players)
        if assignment is None:
            roles = POWERED_ROLES + [Role.FOOT_SOLDIER] * (len(ids) - len(POWERED_ROLES))
            self.rng.shuffle(roles)
            crimson = set(self.rng.sample(ids, len(ids) // 2))
            assignment = {
                pid: (role, Faction.CRIMSON if pid in crimson else Faction.AZURE)
                for pid, role in zip(ids, roles)
            }
        for pid, (role, faction) in assignment.items():
            self.state.players[pid] = PlayerState(
                player_id=pid,
                role=role,
                faction=faction,
                cleaner_charges=self.config.cleaner_charges if role is Role.CLEANER else 0,
            )
            self._private(pid, RoleAssigned(role=role, faction=faction))
            if role is Role.ANCHOR:
                self._private(pid, AnchorNotice())
        self._public(GameStarted(round=0, players=ids))

    # --- game loop ---------------------------------------------------------

    def run_game(self) -> GameOver:
        if not self.state.players:
            self.setup()
        while self.state.round_number < self.config.max_rounds:
            result = self.run_round()
            if result is not None:
                return result
        return self._sudden_death()

    def run_round(self) -> GameOver | None:
        self.state.round_number += 1
        self._run_night()
        self._run_realignment()
        self._run_council()
        return self._run_vote()

    # --- phase 1: night ------------------------------------------------------

    def _run_night(self) -> None:
        st = self.state
        st.phase = Phase.NIGHT
        for ps in st.players.values():
            ps.mirror_copied = None
            ps.cleaner_armed = False
        # Everyone is prompted every night — Foot Soldiers just pass — so the
        # timing of prompts itself leaks nothing about who holds a power.
        for pid in st.living():
            legal = self._legal_night_actions(pid)
            view = build_private_view(st, pid, legal, self._night_notes(pid))
            action = self.players[pid].choose_night_action(view)
            action = self._validated_night(pid, action, legal)
            self._resolve_night(pid, action)
        self._public(NightPassed(round=st.round_number))
        self._hook(Phase.NIGHT)

    def _legal_night_actions(self, pid: PlayerId) -> list[str]:
        ps = self.state.players[pid]
        if ps.role is Role.SEER:
            return ["seer_peek", "pass"]
        if ps.role is Role.CLEANER and ps.cleaner_charges > 0:
            return ["cleaner_arm", "pass"]
        if ps.role is Role.MIRROR and not ps.mirror_used:
            return ["mirror_copy", "pass"]
        return ["pass"]

    def _night_notes(self, pid: PlayerId) -> list[str]:
        notes = []
        role = self.state.players[pid].role
        if role is Role.SEER:
            notes.append("You may peek one other living player's current faction.")
        elif role is Role.CLEANER:
            charges = self.state.players[pid].cleaner_charges
            notes.append(
                f"You may arm a wipe ({charges} charges left): if anyone is "
                "eliminated today, their role and faction stay hidden."
            )
        elif role is Role.MIRROR and not self.state.players[pid].mirror_used:
            notes.append("Once per game you may copy another living player's power for one round.")
        if self.state.round_number % self.config.realignment_every == 0:
            notes.append("A realignment fires this round.")
        return notes

    def _validated_night(
        self, pid: PlayerId, action: NightAction, legal: list[str]
    ) -> NightAction:
        living = self.state.living()
        ok = action.action in legal
        if isinstance(action, (SeerPeek, MirrorCopy)):
            ok = ok and action.target in living and action.target != pid
        if not ok:
            self._hidden(f"R{self.state.round_number}: illegal night action by "
                         f"{pid} ({action.action}), substituted pass")
            return PassAction()
        return action

    def _resolve_night(self, pid: PlayerId, action: NightAction) -> None:
        st = self.state
        ps = st.players[pid]
        if isinstance(action, SeerPeek):
            target_faction = st.players[action.target].faction  # faction at time of peek
            self._private(pid, SeerResult(
                round=st.round_number, target=action.target, faction=target_faction))
        elif isinstance(action, CleanerArm):
            if action.arm:
                ps.cleaner_armed = True
        elif isinstance(action, MirrorCopy):
            ps.mirror_used = True
            copied = st.players[action.target].role
            ps.mirror_copied = copied
            self._private(pid, MirrorCopied(
                round=st.round_number, target=action.target, copied_role=copied))
            self._resolve_mirror_night_power(pid, copied)
        # PassAction: nothing happens.

    def _resolve_mirror_night_power(self, pid: PlayerId, copied: Role) -> None:
        """Copying Seer/Cleaner grants an immediate second night decision.

        Copying Agent/Anchor takes effect in this round's realignment phase;
        copying Foot Soldier (or the other side of a bad gamble) does nothing.
        """
        if copied not in (Role.SEER, Role.CLEANER):
            return
        st = self.state
        legal = ["seer_peek", "pass"] if copied is Role.SEER else ["cleaner_arm", "pass"]
        note = f"You now wield the {copied.upper()}'s power tonight."
        view = build_private_view(st, pid, legal, [note])
        action = self.players[pid].choose_night_action(view)
        action = self._validated_night(pid, action, legal)
        if isinstance(action, SeerPeek):
            self._private(pid, SeerResult(
                round=st.round_number, target=action.target,
                faction=st.players[action.target].faction))
        elif isinstance(action, CleanerArm) and action.arm:
            # Mirror-as-Cleaner wipes without consuming the real Cleaner's charges.
            st.players[pid].cleaner_armed = True

    # --- phase 2: realignment --------------------------------------------------

    def _run_realignment(self) -> None:
        st = self.state
        st.phase = Phase.REALIGNMENT
        r = st.round_number
        n = self.config.realignment_every
        if r % n != 0:
            self._public(RealignmentSkipped(round=r, next_in=n - (r % n)))
            self._hook(Phase.REALIGNMENT)
            return

        flippers = [
            pid for pid in st.living()
            if st.players[pid].role is Role.AGENT
            or st.players[pid].mirror_copied is Role.AGENT
        ]
        targets: set[PlayerId] = set()
        for pid in flippers:
            view = build_private_view(
                st, pid, ["agent_flip"],
                ["Choose one living player whose allegiance secretly flips. "
                 "Targeting yourself is legal cover."])
            act = self.players[pid].choose_flip_target(view)
            target = act.target
            if target not in st.living():
                target = self.rng.choice(st.living())
                self._hidden(f"R{r}: illegal flip target by {pid}, substituted {target}")
            # Confirmed even if the flip later fizzles on the Anchor — telling
            # the flipper "it failed" would out the Anchor.
            self._private(pid, AgentFlipConfirmed(round=r, target=target))
            targets.add(target)

        if not flippers:
            # Bible: "the engine, if no Agent lives". Immune players excluded
            # up front so the engine's flip always lands.
            candidates = [p for p in st.living() if not self._immune_to_flip(p)]
            if candidates:
                targets.add(self.rng.choice(candidates))

        for target in sorted(targets):
            if self._immune_to_flip(target):
                self._hidden(f"R{r}: flip on {target} fizzled (anchor immunity)")
                continue
            ps = st.players[target]
            ps.faction = _other_faction(ps.faction)
            self._private(target, YouWereFlipped(round=r, new_faction=ps.faction))
            self._hidden(f"R{r}: {target} flipped to {ps.faction}")
            st.flip_history.append((r, target))

        # Announced even if every flip fizzled: the public must not be able to
        # distinguish "someone flipped" from "the Agent hit the Anchor".
        self._public(RealignmentOccurred(round=r))
        self._hook(Phase.REALIGNMENT)

    def _immune_to_flip(self, pid: PlayerId) -> bool:
        ps = self.state.players[pid]
        return ps.role is Role.ANCHOR or ps.mirror_copied is Role.ANCHOR

    # --- phase 3: council ------------------------------------------------------

    def _run_council(self) -> None:
        st = self.state
        st.phase = Phase.COUNCIL
        for pid in st.living():
            # Rebuild the view per speaker so later speakers see earlier statements.
            view = build_private_view(
                st, pid, ["statement"],
                ["Make one public statement: claim, accuse, defend, or bluff."])
            act = self.players[pid].make_statement(view)
            accused = act.accused if act.accused in st.living() and act.accused != pid else None
            self._public(CouncilStatement(
                round=st.round_number, speaker=pid, statement=act.statement,
                claimed_role=act.claimed_role, accused=accused))
        self._hook(Phase.COUNCIL)

    # --- phase 4: vote -----------------------------------------------------------

    def _run_vote(self) -> GameOver | None:
        st = self.state
        st.phase = Phase.VOTE
        living = st.living()
        votes: dict[PlayerId, PlayerId] = {}
        for pid in living:
            view = build_private_view(
                st, pid, ["vote"], ["Vote to banish one player (not yourself)."])
            act = self.players[pid].vote(view)
            target = act.target
            if target not in living or target == pid:
                target = self.rng.choice([q for q in living if q != pid])
                self._hidden(f"R{st.round_number}: illegal vote by {pid}, "
                             f"substituted {target}")
            votes[pid] = target

        tally = Counter(votes.values()).most_common()
        tied = len(tally) > 1 and tally[0][1] == tally[1][1]
        eliminated = None if tied else tally[0][0]
        self._public(VoteResult(
            round=st.round_number, votes=votes, eliminated=eliminated, tied=tied))
        if eliminated is not None:
            self._eliminate(eliminated)
        result = self._win_check()
        self._hook(Phase.VOTE)
        return result

    def _eliminate(self, victim: PlayerId) -> None:
        st = self.state
        # Anyone armed and alive at the moment of elimination can wipe —
        # including the victim wiping their own corpse.
        wipers = [pid for pid in st.living() if st.players[pid].cleaner_armed]
        ps = st.players[victim]
        ps.alive = False
        if wipers:
            wiper = wipers[0]  # seating order breaks the (rare) two-wiper tie
            if st.players[wiper].role is Role.CLEANER:
                st.players[wiper].cleaner_charges -= 1
            self._private(wiper, CleanerWipeApplied(
                round=st.round_number, target=victim))
            self._hidden(f"R{st.round_number}: {wiper} wiped {victim}'s corpse "
                         f"(was {ps.role}/{ps.faction})")
            self._public(PlayerEliminated(
                round=st.round_number, player=victim,
                revealed_role=None, revealed_faction=None, wiped=True))
        else:
            self._public(PlayerEliminated(
                round=st.round_number, player=victim,
                revealed_role=ps.role, revealed_faction=ps.faction))

    def _win_check(self) -> GameOver | None:
        st = self.state
        living = st.living()
        crimson = [p for p in living if st.players[p].faction is Faction.CRIMSON]
        if not crimson:
            return self._game_over(Faction.AZURE, living)
        if len(crimson) == len(living):
            return self._game_over(Faction.CRIMSON, living)
        return None

    def _sudden_death(self) -> GameOver:
        """Max rounds reached: the larger faction wins; tie goes to Azure."""
        st = self.state
        living = st.living()
        crimson = [p for p in living if st.players[p].faction is Faction.CRIMSON]
        winner = Faction.CRIMSON if len(crimson) > len(living) - len(crimson) else Faction.AZURE
        return self._game_over(winner, living)

    def _game_over(self, winner: Faction, survivors: list[PlayerId]) -> GameOver:
        event = GameOver(winner=winner, survivors=survivors)
        self._public(event)
        return event

    # --- logging helpers -------------------------------------------------------

    def _public(self, event: PublicEvent) -> None:
        self.state.public_log.append(event)

    def _private(self, pid: PlayerId, event: PrivateEvent) -> None:
        self.state.private_log.setdefault(pid, []).append(event)

    def _hidden(self, message: str) -> None:
        # The "[HIDDEN]" canary lets tests prove this log never leaks anywhere.
        self.state.hidden_log.append(f"[HIDDEN] {message}")

    def _hook(self, phase: Phase) -> None:
        if self.phase_hook is not None:
            self.phase_hook(self.state, phase)
