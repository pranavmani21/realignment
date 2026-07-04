"""ConsoleRenderer — the human's window into the game, built on rich.

Renders ONLY what the human seat is entitled to see: the public log and their
own PrivateView. It keeps an offset so each prompt shows just what's new.
"""

from rich.console import Console
from rich.panel import Panel
from rich.prompt import IntPrompt, Prompt

from realignment.llm.prompts import render_private_event, render_public_event
from realignment.models import PrivateView

FACTION_STYLE = {"crimson": "bold red", "azure": "bold blue"}


class ConsoleRenderer:
    def __init__(self) -> None:
        self.console = Console()
        self._public_seen = 0
        self._private_seen = 0

    # --- display -------------------------------------------------------------

    def show_role_card(self, view: PrivateView, role_card: str) -> None:
        style = FACTION_STYLE[view.your_faction]
        self.console.print(Panel(
            f"You are [bold]{view.you}[/bold] — the [bold]{view.your_role.upper()}[/bold].\n"
            f"Faction: [{style}]{view.your_faction.upper()}[/{style}]\n\n{role_card}",
            title="YOUR ROLE (secret)", border_style="magenta"))

    def catch_up(self, view: PrivateView) -> None:
        """Print public and private events that appeared since the last prompt."""
        new_public = view.public_log[self._public_seen:]
        if new_public:
            self.console.print()
            for event in new_public:
                self.console.print(f"[dim]•[/dim] {render_public_event(event)}")
            self._public_seen = len(view.public_log)
        new_private = view.your_private_events[self._private_seen:]
        if new_private:
            for event in new_private:
                self.console.print(
                    f"[magenta]🔒 (only you know) {render_private_event(event)}[/magenta]")
            self._private_seen = len(view.your_private_events)
        # A flip changes your team mid-game; make sure it's impossible to miss.
        style = FACTION_STYLE[view.your_faction]
        self.console.print(
            f"[dim]R{view.round_number} {view.phase.upper()} — you are "
            f"[/dim][{style}]{view.your_faction.upper()}[/{style}]")
        for note in view.notes:
            self.console.print(f"[yellow]NOTE: {note}[/yellow]")

    # --- input helpers ---------------------------------------------------------

    def pick_player(self, prompt: str, candidates: list[str]) -> str:
        for i, name in enumerate(candidates, 1):
            self.console.print(f"  {i}. {name}")
        idx = IntPrompt.ask(
            prompt, choices=[str(i) for i in range(1, len(candidates) + 1)],
            console=self.console)
        return candidates[idx - 1]

    def ask_choice(self, prompt: str, choices: list[str]) -> str:
        return Prompt.ask(prompt, choices=choices, console=self.console)

    def ask_text(self, prompt: str) -> str:
        return Prompt.ask(prompt, console=self.console)

    def wait_enter(self, message: str) -> None:
        Prompt.ask(f"[dim]{message} (enter to continue)[/dim]",
                   default="", show_default=False, console=self.console)
