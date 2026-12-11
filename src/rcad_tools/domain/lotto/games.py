"""The PCSO 6-number lotto games this service checks."""

import re
from enum import Enum
from typing import Final, Self

_PICK_TOKEN: Final = re.compile(r"\b6\s*/\s*(\d{2})\b")


class LottoGame(Enum):
    """A 6-number game, identified by its highest drawable number."""

    ULTRA_LOTTO = ("Ultra Lotto 6/58", 58)
    GRAND_LOTTO = ("Grand Lotto 6/55", 55)
    SUPERLOTTO = ("Superlotto 6/49", 49)
    MEGALOTTO = ("Megalotto 6/45", 45)
    LOTTO = ("Lotto 6/42", 42)

    @property
    def display_name(self) -> str:
        """The game's name as shown to clients, e.g. ``Ultra Lotto 6/58``."""
        name: str = self.value[0]
        return name

    @property
    def max_number(self) -> int:
        """The highest number the game can draw."""
        top: int = self.value[1]
        return top

    @classmethod
    def from_pcso_name(cls, name: str) -> Self | None:
        """Resolve a game name as PCSO prints it, or None for games out of scope.

        Matching is on the ``6/NN`` token, so spelling and spacing variants
        (``SuperLotto 6/49``, ``Superlotto 6 / 49``) resolve alike, and digit
        games such as ``6D Lotto`` do not resolve at all.
        """
        token = _PICK_TOKEN.search(name)
        if token is None:
            return None
        max_number = int(token.group(1))
        return next((game for game in cls if game.max_number == max_number), None)
