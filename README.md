# REALIGNMENT

A hidden-roles social deception game with shifting loyalties, for 1 human + 5 AI bots
powered by a local LLM (Ollama).

Two factions — **Crimson** and **Azure** — fight to eliminate each other. Every player
holds a secret allegiance, and every few rounds a secret **Realignment** flips some
players' loyalties. Nobody is told who moved.

Design doc: `docs/REALIGNMENT_bible.md`

## Architecture

Strict layering so information leaks are structurally impossible:

- `src/realignment/models/` — shared vocabulary: enums, action schemas, events, `PrivateView`
- `src/realignment/engine/` — true hidden state + rules; the only layer that knows secrets
- `src/realignment/players/` — Random / LLM / Human players; they see only a `PrivateView`
- `src/realignment/llm/` — Ollama client (structured outputs) + prompts
- `src/realignment/ui/` — terminal rendering for the human seat
- `src/realignment/web/` — browser UI: FastAPI + WebSocket bridge to the sync engine

The cardinal rule: the engine must never leak who flipped in a realignment.
`engine/view_builder.py` is the single choke point where player views are built,
and `tests/test_secrecy_invariants.py` enforces the rule mechanically.

## Setup

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[dev]
ollama pull qwen3:8b
```

## Run

```powershell
pytest -q                                  # engine tests (no LLM needed)
python scripts\rung1_demo.py               # one validated LLM move
python -m realignment --seed 7             # play in the terminal: you + 5 bots
python -m realignment.web                  # play in the browser (recommended)
```

The web UI opens at http://127.0.0.1:8000 — pick a seed and model in the
lobby, or choose "practice bots" for instant mindless opponents while you
learn the interface.
