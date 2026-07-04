"""Player interface. Random, LLM, and human players are interchangeable because
they all implement these four decisions and receive only a PrivateView."""

from abc import ABC, abstractmethod

from realignment.models import (
    AgentFlip,
    NightAction,
    PlayerId,
    PrivateView,
    StatementAction,
    VoteAction,
)


class Player(ABC):
    def __init__(self, player_id: PlayerId) -> None:
        self.player_id = player_id

    @abstractmethod
    def choose_night_action(self, view: PrivateView) -> NightAction: ...

    @abstractmethod
    def choose_flip_target(self, view: PrivateView) -> AgentFlip: ...

    @abstractmethod
    def make_statement(self, view: PrivateView) -> StatementAction: ...

    @abstractmethod
    def vote(self, view: PrivateView) -> VoteAction: ...
