"""Pruebas del ayudante: la lectura de /proc, la elección de teclados y el protocolo."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from py_lockkeyboard import grabber

SAMPLE = (Path(__file__).parent / "devices.txt").read_text()


def chosen(text: str = SAMPLE) -> list[str]:
    # Las listas de /proc de la muestra son de un equipo de 64 bits
    return [d.name for d in grabber.keyboards(grabber.parse(text, bits=64))]


def test_bitmap_joins_words():
    assert grabber.bitmap("1 0", bits=64) == 1 << 64
    assert grabber.bitmap("120013", bits=64) == 0x120013


def test_parse_reads_every_device():
    devices = grabber.parse(SAMPLE, bits=64)
    assert len(devices) == 12
    dell = next(d for d in devices if d.name == "Dell KB216 Wired Keyboard")
    assert dell.node == "/dev/input/event9"
    assert dell.port == "usb-0000:00:14.0-5"
    assert dell.typing


def test_keyboards_and_their_extra_keys():
    assert chosen() == [
        "Logitech USB Receiver",
        "Logitech USB Receiver System Control",
        "Dell KB216 Wired Keyboard",
        "Dell KB216 Wired Keyboard System Control",
        "Dell KB216 Wired Keyboard Consumer Control",
    ]


def test_pointers_and_buttons_stay_free():
    names = chosen()
    # The mouse, and the interface that carries its wheel
    assert "Logitech USB Receiver Mouse" not in names
    assert "Logitech USB Receiver Consumer Control" not in names
    # Botones del equipo, que no son de ningún teclado
    assert not any(n in names for n in ("Sleep Button", "Power Button", "Video Bus", "HP WMI hotkeys"))


OTHER = (Path(__file__).parent / "devices_other.txt").read_text()


def test_laptop_bluetooth_and_odd_devices():
    # Teclado de portátil, teclado Bluetooth, y el teclado que trae el ratón G502
    assert chosen(OTHER) == [
        "AT Translated Set 2 keyboard",
        "Logitech G502 HERO Gaming Mouse Keyboard",
        "Magic Keyboard",
    ]


def test_every_pointer_stays_free():
    for text in (SAMPLE, OTHER):
        devices = grabber.parse(text, bits=64)
        # Por nodo, no por nombre: dos del receptor Logitech se llaman igual
        taken = {d.node for d in grabber.keyboards(devices)}
        free = {d.node for d in grabber.pointers(devices)}
        assert free and not taken & free
    free = {d.name for d in grabber.pointers(grabber.parse(OTHER, bits=64))}
    assert free >= {
        "ELAN0790:00 04F3:3140 Touchpad",
        "SynPS/2 Synaptics TouchPad",
        "TPPS/2 Elan TrackPoint",
        "Mini Keyboard with Touchpad",
        "Logitech G502 HERO Gaming Mouse",
        "Wacom Intuos S Pen",
        "Wacom Intuos S Pad",
        "MX Master 3S Mouse",
    }


def test_keyboard_with_its_own_touchpad_is_left_free():
    # Teclado y touchpad en un mismo dispositivo: gana el puntero
    assert "Mini Keyboard with Touchpad" not in chosen(OTHER)


def test_pointer_buttons_without_axes():
    # Botones de ratón, o un manejador mouseN, bastan para dejarlo libre
    buttons = grabber.Device(name="x", handlers=["kbd", "event1"], ev=1 << grabber.EV_KEY, key=1 << 0x110)
    handler = grabber.Device(name="y", handlers=["kbd", "mouse0", "event2"], ev=1 << grabber.EV_KEY)
    assert buttons.pointer and handler.pointer


def test_bluetooth_extras_by_device_not_by_adapter():
    # Todo Bluetooth comparte el Phys del adaptador: los auriculares y las
    # teclas del ratón MX no son extras del Magic Keyboard
    names = chosen(OTHER)
    assert "Headphones (AVRCP)" not in names
    assert "MX Master 3S Keyboard" not in names


def test_no_keyboard_no_extras():
    # Sin el teclado Dell, sus interfaces extra tampoco entran
    blocks = [b for b in SAMPLE.split("\n\n") if 'Name="Dell KB216 Wired Keyboard"' not in b]
    assert not any(n.startswith("Dell") for n in chosen("\n\n".join(blocks)))


def test_eviocgkey_request():
    # Lo mismo que _IOC(_IOC_READ, 'E', 0x18, 96) en C
    assert grabber.eviocgkey(96) == 0x80604518


# --- protocolo: serve() con una tubería en lugar de stdin ---

def pipe_with(data: bytes, close: bool = False) -> int:
    r, w = os.pipe()
    os.write(w, data)
    if close:
        os.close(w)
    else:
        # El extremo de escritura queda abierto hasta el fin de la prueba
        pipe_with.keep.append(w)
    return r


pipe_with.keep = []


@pytest.fixture(autouse=True)
def close_pipes():
    yield
    while pipe_with.keep:
        os.close(pipe_with.keep.pop())


def test_serve_release():
    assert grabber.serve(pipe_with(b"release\n"), [], 5) == "release"


def test_serve_end_of_input():
    assert grabber.serve(pipe_with(b"", close=True), [], 5) == "eof"


def test_serve_deadline():
    start = time.monotonic()
    assert grabber.serve(pipe_with(b""), [], 0.2) == "deadline"
    assert time.monotonic() - start < 2


def test_serve_new_deadline():
    # Un plazo nuevo de 0,3 s reemplaza al de 30
    start = time.monotonic()
    assert grabber.serve(pipe_with(b"deadline 0.3\n"), [], 30) == "deadline"
    assert time.monotonic() - start < 3


def test_deadline_has_a_cap(monkeypatch):
    # Ni al arrancar ni con "deadline" se pasa del tope
    monkeypatch.setattr(grabber, "MAX_DEADLINE", 0.2)
    start = time.monotonic()
    assert grabber.serve(pipe_with(b""), [], 1e9) == "deadline"
    assert grabber.serve(pipe_with(b"deadline 1e9\n"), [], 0.1) == "deadline"
    assert time.monotonic() - start < 3


def test_serve_bad_lines(capsys):
    assert grabber.serve(pipe_with(b"hello\ndeadline x\nrelease\n"), [], 5) == "release"
    out = capsys.readouterr().out
    assert "error unknown command hello" in out
    assert "error bad deadline x" in out


def test_helper_runs_as_a_loose_file():
    # pkexec lo corre así, sin el paquete a mano: debe arrancar igual
    done = subprocess.run([sys.executable, "-I", str(Path(grabber.__file__)), "--help"],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0
    assert "--deadline" in done.stdout
