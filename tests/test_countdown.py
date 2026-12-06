"""Pruebas de la cuenta regresiva, con un reloj falso."""

from __future__ import annotations

from py_lockkeyboard.countdown import Countdown, clock_text


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_counts_down():
    clock = Clock()
    c = Countdown(clock)
    assert not c.running and c.remaining() == 0
    c.start(30)
    clock.now += 10
    assert c.remaining() == 20
    assert not c.done()
    clock.now += 25
    assert c.remaining() == 0 and c.done()


def test_lap_adds_time():
    clock = Clock()
    c = Countdown(clock)
    c.start(30)
    clock.now += 20
    c.add(30)
    assert c.remaining() == 40
    # La barra se mide contra el total nuevo
    assert c.fraction() == 1.0


def test_lap_after_the_end_counts_from_now():
    clock = Clock()
    c = Countdown(clock)
    c.start(5)
    clock.now += 8
    c.add(30)
    assert c.remaining() == 30


def test_lap_before_start_does_nothing():
    c = Countdown(Clock())
    c.add(30)
    assert not c.running


def test_clock_text():
    assert clock_text(30) == "0:30"
    assert clock_text(29.01) == "0:30"
    assert clock_text(0.2) == "0:01"
    assert clock_text(0) == "0:00"
    assert clock_text(90) == "1:30"
