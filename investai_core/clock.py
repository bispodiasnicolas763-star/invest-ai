"""Relogio injetavel — elimina data-dependencia dos testes (invariante I7)."""

from datetime import datetime, timedelta, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Retorna o tempo atual consciente do fuso (UTC)."""
        ...


class SystemClock:
    """Relogio de sistema (UTC)."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FrozenClock:
    """Relogio congelado para testes deterministicos."""

    def __init__(self, start: datetime):
        if start.tzinfo is None:
            raise ValueError("FrozenClock exige datetime com fuso.")
        self._current = start

    def now(self) -> datetime:
        return self._current

    def advance(self, seconds: float) -> datetime:
        self._current = self._current + timedelta(seconds=seconds)
        return self._current

    def set(self, moment: datetime) -> None:
        if moment.tzinfo is None:
            raise ValueError("FrozenClock exige datetime com fuso.")
        self._current = moment
