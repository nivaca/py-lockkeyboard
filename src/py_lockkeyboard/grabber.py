"""Ayudante que bloquea los teclados: los toma en exclusiva con EVIOCGRAB.

Corre en un proceso aparte, con permisos de administrador (por pkexec) si el
usuario no puede leer /dev/input. Mientras tiene los teclados, ni el
escritorio ni ningún otro programa recibe sus teclas. Solo usa la
biblioteca estándar y no importa nada del paquete, porque pkexec lo corre
como un archivo suelto (python3 -I grabber.py).

Protocolo, una línea por mensaje:
  salida:  "device RUTA NOMBRE", "locked N", "released", "error TEXTO"
  entrada: "deadline SEGUNDOS" (nuevo plazo de seguridad), "release"
El fin de la entrada (el programa principal se cerró o murió) suelta los
teclados, y también los suelta el plazo de seguridad al vencerse.
"""

from __future__ import annotations

import argparse
import fcntl
import os
import select
import signal
import struct
import sys
import time
from dataclasses import dataclass, field

# _IOW('E', 0x90, int): toma o suelta un dispositivo
EVIOCGRAB = 0x40044590
# Tamaño del mapa de teclas (KEY_MAX = 0x2ff)
KEY_BYTES = (0x2FF + 7) // 8 + 1

# Tipos de evento (bits de la línea "B: EV=")
EV_KEY, EV_REL, EV_ABS, EV_REP = 1, 2, 3, 20
# Teclas que solo tiene un teclado de verdad: Q, A, Z, Intro, Espacio
TYPING_KEYS = (16, 30, 44, 28, 57)
# Botones de punteros: de ratón (BTN_LEFT..BTN_TASK), de tableta y pantalla
# táctil (BTN_DIGI..BTN_STYLUS3, con BTN_TOUCH y BTN_TOOL_FINGER)
POINTER_BUTTONS = (*range(0x110, 0x118), *range(0x140, 0x150))
# Manejadores que solo tienen los punteros y los mandos de juego
POINTER_HANDLERS = ("mouse", "js")

# Bits de cada palabra de los mapas en /proc (un long de C)
WORD_BITS = struct.calcsize("l") * 8

PROC_DEVICES = "/proc/bus/input/devices"
# Nunca más de dos horas bloqueado, pida lo que pida quien lo llame (el
# ayudante instalado corre sin contraseña)
MAX_DEADLINE = 7200.0


def eviocgkey(length: int) -> int:
    """_IOC(_IOC_READ, 'E', 0x18, length): the state of every key."""
    return (2 << 30) | (length << 16) | (ord("E") << 8) | 0x18


@dataclass
class Device:
    """Un dispositivo de entrada, como lo describe /proc/bus/input/devices."""

    name: str = ""
    phys: str = ""
    uniq: str = ""
    handlers: list[str] = field(default_factory=list)
    ev: int = 0
    key: int = 0

    @property
    def node(self) -> str | None:
        """/dev/input/eventN, or None if it has no event handler."""
        for h in self.handlers:
            if h.startswith("event"):
                return f"/dev/input/{h}"
        return None

    @property
    def port(self) -> str:
        """Phys without its last part: the same for every interface of one device."""
        return self.phys.rsplit("/", 1)[0] if "/" in self.phys else self.phys

    @property
    def group(self) -> tuple[str, str]:
        """Lo que comparten las interfaces de un mismo aparato: el puerto y
        el Uniq (en Bluetooth el Phys es el del adaptador, igual para todos,
        y lo que distingue cada aparato es su dirección, en Uniq)."""
        return self.port, self.uniq

    def has_ev(self, bit: int) -> bool:
        return bool(self.ev >> bit & 1)

    def has_key(self, code: int) -> bool:
        return bool(self.key >> code & 1)

    @property
    def pointer(self) -> bool:
        """Whether it is, or may be, a pointer: a mouse, touchpad, trackpoint,
        tablet, touch screen or joystick. Such a device is never locked."""
        # Ejes relativos (ratón, rueda) o absolutos (touchpad, tableta)
        if self.has_ev(EV_REL) or self.has_ev(EV_ABS):
            return True
        # Botones de ratón o de toque, aunque no tenga ejes
        if any(self.has_key(k) for k in POINTER_BUTTONS):
            return True
        return any(h.startswith(POINTER_HANDLERS) for h in self.handlers)

    @property
    def typing(self) -> bool:
        """A real keyboard: letters, Enter, Space and key repeat."""
        return (self.has_ev(EV_KEY) and self.has_ev(EV_REP) and not self.pointer
                and all(self.has_key(k) for k in TYPING_KEYS))


def bitmap(words: str, bits: int = WORD_BITS) -> int:
    """A bitmap of /proc ("1f 0 ffff", most significant word first) as one int."""
    value = 0
    for w in words.split():
        value = (value << bits) | int(w, 16)
    return value


def parse(text: str, bits: int = WORD_BITS) -> list[Device]:
    """Los dispositivos de un texto con el formato de /proc/bus/input/devices."""
    devices = []
    for block in text.split("\n\n"):
        dev = Device()
        seen = False
        for line in block.splitlines():
            # Cada línea es "X: Clave=valor"
            kind, _, rest = line.partition(": ")
            key, _, value = rest.partition("=")
            if kind == "N" and key == "Name":
                dev.name = value.strip('"')
                seen = True
            elif kind == "P" and key == "Phys":
                dev.phys = value
            elif kind == "U" and key == "Uniq":
                dev.uniq = value
            elif kind == "H" and key == "Handlers":
                dev.handlers = value.split()
            elif kind == "B" and key == "EV":
                dev.ev = bitmap(value, bits)
            elif kind == "B" and key == "KEY":
                dev.key = bitmap(value, bits)
        if seen:
            devices.append(dev)
    return devices


def keyboards(devices: list[Device]) -> list[Device]:
    """Los teclados que hay que bloquear.

    Entran los teclados de verdad y, de su mismo aparato (el mismo puerto y
    el mismo Uniq), las interfaces de teclas extra (multimedia, apagado).
    Nada que sea o pueda ser un puntero entra nunca: ni ratones ni touchpads,
    ni la interfaz que lleva la rueda de un ratón inalámbrico.
    """
    full = [d for d in devices if d.typing and d.node]
    groups = {d.group for d in full if d.port}
    extra = [d for d in devices
             if all(d is not f for f in full) and d.node and d.group in groups
             and "kbd" in d.handlers and d.has_ev(EV_KEY)]
    # Última barrera: un puntero queda libre pase lo que pase
    chosen = [d for d in full + extra if not d.pointer]
    # Keep the order of /proc
    return [d for d in devices if any(d is c for c in chosen)]


def pointers(devices: list[Device]) -> list[Device]:
    """Los punteros, que siempre quedan libres (para --list)."""
    return [d for d in devices if d.pointer and d.node]


def scan(path: str = PROC_DEVICES) -> list[Device]:
    """Every input device of this computer."""
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse(f.read())


def detect(path: str = PROC_DEVICES) -> list[Device]:
    """The keyboards of this computer."""
    return keyboards(scan(path))


def keys_down(fd: int) -> bool:
    """Whether any key of the device is held down right now."""
    buf = bytearray(KEY_BYTES)
    fcntl.ioctl(fd, eviocgkey(KEY_BYTES), buf, True)
    return any(buf)


def wait_keys_up(fds: list[int], limit: float = 3.0) -> None:
    """Espera a que se suelten las teclas (la de Intro de la contraseña, por
    ejemplo): una tecla tomada a medio pulsar se quedaría repitiendo."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            if not any(keys_down(fd) for fd in fds):
                return
        except OSError:
            return
        time.sleep(0.02)


def say(line: str) -> None:
    """Una línea para el programa principal."""
    try:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        # El otro lado ya no está; el bucle lo notará en la entrada
        pass


def drain(fd: int) -> None:
    """Read and drop what a grabbed device has sent."""
    try:
        while os.read(fd, 4096):
            pass
    except (BlockingIOError, OSError):
        pass


def serve(stdin: int, fds: list[int], deadline: float, clock=time.monotonic) -> str:
    """Espera órdenes hasta soltar los teclados; devuelve el motivo.

    Los motivos son "release" (lo pidió el programa), "eof" (se cerró la
    entrada) y "deadline" (se venció el plazo de seguridad).
    """
    end = clock() + min(MAX_DEADLINE, deadline)
    pending = b""
    while True:
        left = end - clock()
        if left <= 0:
            return "deadline"
        ready, _, _ = select.select([stdin, *fds], [], [], left)
        for fd in ready:
            if fd != stdin:
                # Teclas del teclado tomado: se tiran
                drain(fd)
                continue
            chunk = os.read(stdin, 1024)
            if not chunk:
                return "eof"
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                words = line.decode(errors="replace").split()
                if words == ["release"]:
                    return "release"
                if len(words) == 2 and words[0] == "deadline":
                    try:
                        # El plazo cuenta desde ahora, con su tope
                        end = clock() + min(MAX_DEADLINE, max(0.0, float(words[1])))
                    except ValueError:
                        say(f"error bad deadline {words[1]}")
                elif words:
                    say(f"error unknown command {' '.join(words)}")


def grab(nodes: list[str]) -> tuple[list[int], list[str]]:
    """Abre y toma los dispositivos: (descriptores tomados, errores)."""
    opened, errors = [], []
    for node in nodes:
        try:
            opened.append((node, os.open(node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)))
        except OSError as e:
            errors.append(f"{node}: {e.strerror}")
    # Antes de tomar nada, que no quede una tecla pulsada
    wait_keys_up([fd for _, fd in opened])
    taken = []
    for node, fd in opened:
        try:
            fcntl.ioctl(fd, EVIOCGRAB, 1)
            taken.append(fd)
        except OSError as e:
            # EBUSY: otro programa ya lo tiene tomado
            errors.append(f"{node}: {e.strerror}")
            os.close(fd)
    return taken, errors


def release(fds: list[int]) -> None:
    """Suelta y cierra los dispositivos (cerrar ya basta, pero mejor ser claro)."""
    for fd in fds:
        try:
            fcntl.ioctl(fd, EVIOCGRAB, 0)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Grab the keyboards until told to release them.")
    parser.add_argument("--deadline", type=float, default=40.0,
                        help="release anyway after this many seconds without a new deadline (default: 40)")
    args = parser.parse_args(argv)

    # SIGTERM, SIGHUP: salir por finally, que suelta los teclados
    def stop(signum, frame):
        raise SystemExit(1)

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stop)

    try:
        found = detect()
    except OSError as e:
        say(f"error {PROC_DEVICES}: {e.strerror}")
        return 1
    for dev in found:
        say(f"device {dev.node} {dev.name}")
    fds, errors = grab([d.node for d in found if d.node])
    for e in errors:
        say(f"error {e}")
    if not fds:
        say("error no keyboard could be locked")
        return 1
    try:
        say(f"locked {len(fds)}")
        serve(sys.stdin.fileno(), fds, args.deadline)
    finally:
        release(fds)
        say("released")
    return 0


if __name__ == "__main__":
    sys.exit(main())
