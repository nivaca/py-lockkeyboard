"""La cuenta regresiva del bloqueo, sin nada de Tk, para poder probarla sola."""

from __future__ import annotations

import math
import time


class Countdown:
    """A countdown that can be given more time while it runs."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        # Instante en que termina; None mientras no empieza
        self.end: float | None = None
        # Total de segundos dados, para la barra de progreso
        self.total = 0.0

    @property
    def running(self) -> bool:
        return self.end is not None

    def start(self, seconds: float) -> None:
        self.end = self.clock() + seconds
        self.total = seconds

    def add(self, seconds: float) -> None:
        """Una vuelta más: suma tiempo a lo que queda."""
        if self.end is None:
            return
        # Si ya se venció, la vuelta cuenta desde ahora
        self.end = max(self.end, self.clock()) + seconds
        self.total = max(self.total, self.remaining())

    def remaining(self) -> float:
        """Seconds left, never below zero."""
        if self.end is None:
            return 0.0
        return max(0.0, self.end - self.clock())

    def done(self) -> bool:
        return self.running and self.remaining() <= 0

    def fraction(self) -> float:
        """Lo que queda, de 0 a 1."""
        if not self.total:
            return 0.0
        return min(1.0, self.remaining() / self.total)


def clock_text(seconds: float) -> str:
    """M:SS, rounded up: 0:30 at the start, 0:01 in the last second."""
    whole = math.ceil(seconds)
    return f"{whole // 60}:{whole % 60:02d}"
