# REALIGNMENT — Game Design Bible

*A hidden-roles social deception game with shifting loyalties, built for 1 human + 5 AI bots.*

---

## 1. Concept

Two factions — **Crimson** and **Azure** — fight to eliminate the other. Every player
holds a secret allegiance. The twist: every few rounds a **Realignment** secretly
reshuffles some players' loyalties. Nobody is told who moved. The teammate you trusted
last round may now be working against you.

You win when your faction is the only one left standing.

**The soul of the game:** the rhythm of *building certainty, then having it detonated*.
Between realignments it plays like readable Werewolf — you form reads on who's Crimson.
At each realignment, every read becomes suspect at once.

**Table:** 6 players — 1 human + 5 AI bots. No networking required; playable solo from
day one. Table size is a config value (scale roles as it grows).

---

## 2. Factions & Win Condition

- Players are split between **Crimson** and **Azure** (start roughly even, e.g. 3/3).
- **Win:** a faction wins the moment the opposing faction has zero living players.
- Allegiance is *secret* and can *change* at realignments (except the Anchor — see roles).

---

## 3. Roles

Six roles for six players, distributed secretly across the two factions. **Every power is
also a claim a player can lie about** — that is the deception engine.

| Role | Power |
|------|-------|
| **Seer** | Once per round, secretly learns one player's *current* true faction. |
| **Agent** | During a realignment, secretly chooses one player to flip (may target self for cover). |
| **Cleaner** | When a player is eliminated, may secretly wipe the corpse's revealed role/allegiance so the table learns nothing. |
| **Anchor** | Immune to realignment — never flips. Knows they are stable; nobody else does. |
| **Mirror** | Once per game, copies another player's power for one round. |
| **Foot Soldier** | No power. Pure social play — claim, accuse, vote. (Fills remaining seats.) |

As the table grows beyond 6, add Foot Soldiers first, then a second powered role.

---

## 4. Round Loop

Four phases. Deliberately separable so the game engine and the AI layer slot together cleanly.

### Phase 1 — Night (hidden actions)
Powered roles secretly submit actions (Seer peeks, Cleaner arms, etc.). Resolved privately
by the engine. No talking.

### Phase 2 — Realignment check
Every **N rounds** (start N=3, tunable) a realignment fires:
- The **Agent** (or the engine, if no Agent lives) flips one or more players' allegiances.
- The change is **secret**. Public announcement says only *"A realignment has occurred."*
- **Never** reveal who moved.
- On non-realignment rounds this phase is skipped and everyone knows it was skipped.

### Phase 3 — Council (talk + claim)
The heart of the game. Each player, in turn, makes a public statement — a claim about
their role, an accusation, a defense, a bluff. This is where AI agents reason aloud and
lie, and where the human reads them.

### Phase 4 — Vote (eliminate)
Everyone votes to banish one player. Majority is eliminated; their role/allegiance is
revealed **unless** a Cleaner wiped it. Run the win check.

Then repeat, tension ratcheting toward each realignment.

---

## 5. The Cardinal Rule: Realignment Secrecy

The secrecy of *who flipped* is the entire game. In code, the engine must **never** leak it:
- not in the public announcement,
- not in any log an agent can see,
- not in a corpse reveal that a Cleaner should have wiped.

Build the engine as a strict layer that hands each agent **only its own private view**.
Information leaks silently destroy the game's tension and are invisible until deep in
playtesting.

---

## 6. Architecture (how it maps to code)

Four separable layers:

1. **Game engine** — runs phases, enforces rules, holds the true hidden state.
   Testable with dummy random players, *no AI attached*.
2. **Agent layer** — each bot receives its private view, returns a *structured* action/claim.
3. **Belief / memory system** — agents track *decaying allegiance probabilities* across
   realignments (the hard, impressive part).
4. **Eval harness** — run thousands of AI-vs-AI games to measure balance, catch-rates,
   and per-model bluffing skill (the published-benchmark angle).

---

## 7. Build Ladder

- **Rung 0** — This bible.
- **Rung 1** — Ollama running locally; one agent takes a private view and returns a
  *validated* structured move. (Kills the scariest unknown first.)
- **Rung 2** — Engine with dummy random players: roles, four-phase loop, realignment
  secrecy, win check. Tested in isolation.
- **Rung 3** — Swap dummies for LLM agents. It plays.
- **Rung 4** — Belief/memory: decaying allegiance probabilities across realignments.
- **Rung 5** — Simple UI so the human sits at the table.
- **Rung 6** — Eval harness, balance the numbers, publish the benchmark, deploy a live link.

Rungs 1–2 are a weekend. The hireable weight is in 4 and 6.

---

## 8. Open Balance Questions (resolve via the eval harness, not by guessing)

- Realignment cadence (N=3?).
- Faction sizes at 6 players (3/3?).
- How many powered roles vs Foot Soldiers.
- Whether the Agent can flip more than one player per realignment.

These are guesses today. Running 1,000 AI-vs-AI games is how you *discover* the right
numbers. The benchmark is both a portfolio flex and the balancing tool.
