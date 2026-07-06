"""Web frontend — a second composition root beside cli.py.

Like cli.py it may import the engine (it composes the game); the players/,
llm/, and ui/ layers still never do. Everything sent to the browser derives
from build_private_view or the public log — the same choke-point discipline
as the terminal UI.
"""
