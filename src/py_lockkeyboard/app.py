"""La ventana de py-lockkeyboard: bloquea el teclado un rato, para limpiarlo.

Muestra una cuenta regresiva grande, un botón para desbloquear ya y otro
para sumar una vuelta más de tiempo. El bloqueo mismo lo hace grabber.py,
en un proceso aparte.
"""

from __future__ import annotations

import argparse
import os
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from . import __version__, desktop, grabber, install
from .countdown import Countdown, clock_text
from .interface import Texts

# Texto de --help, en inglés (es la cara del programa en la línea de comandos)
DESCRIPTION = ("Lock the keyboard for a while, so that it can be cleaned. A window counts down the time "
               "and has buttons to unlock at once or to add more time.")

GRABBER = Path(grabber.__file__).resolve()
INSTALLER = Path(install.__file__).resolve()
# Margen del plazo de seguridad del ayudante sobre la cuenta de la ventana
MARGIN = 10.0
# Each tick of the window, in milliseconds
TICK = 100
# Exit codes of pkexec: dialog dismissed, not authorized
PKEXEC_CANCELLED = (126, 127)


def seconds_arg(text: str) -> int:
    """A number of seconds between 1 and 3600, for argparse."""
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text}") from None
    if not 1 <= n <= 3600:
        raise argparse.ArgumentTypeError("must be between 1 and 3600")
    return n


# Los ayudantes instalados, primero el del RPM
HELPERS = (install.SYSTEM_HELPER, install.HELPER)


def installed_current(installed: str = install.HELPER) -> bool | None:
    """Si el ayudante instalado es el de esta versión (None: no está)."""
    try:
        with open(installed, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    return text == install.helper_text(GRABBER.read_text(encoding="utf-8"))


def installed_helper(helpers=HELPERS) -> str | None:
    """El ayudante instalado que se usará: uno de esta versión, si lo hay;
    si no, cualquiera (el protocolo es el mismo)."""
    usable = [h for h in helpers if os.access(h, os.X_OK)]
    for h in usable:
        if installed_current(h):
            return h
    return usable[0] if usable else None


def helper_command(deadline: float, nodes: list[str] | None = None, helpers=HELPERS) -> list[str]:
    """El comando que corre el ayudante, de la mejor manera que haya:
    directo si los teclados se pueden leer sin más (grupo input); por
    pkexec, sin contraseña, si hay un ayudante instalado; si no, por
    pkexec con grabber.py, que pide la contraseña."""
    if nodes is None:
        try:
            nodes = [d.node for d in grabber.detect() if d.node]
        except OSError:
            nodes = []
    args = ["--deadline", f"{deadline:.0f}"]
    if nodes and all(os.access(n, os.R_OK) for n in nodes):
        return [sys.executable, "-I", str(GRABBER), *args]
    helper = installed_helper(helpers)
    if helper:
        return ["pkexec", helper, *args]
    return ["pkexec", sys.executable, "-I", str(GRABBER), *args]


def run_installer(*args: str) -> int:
    """Corre install.py como root, por pkexec: la única vez que se pide la
    contraseña."""
    if not shutil.which("pkexec"):
        print("py-lockkeyboard: pkexec was not found: install polkit.", file=sys.stderr)
        return 1
    done = subprocess.run(["pkexec", sys.executable, "-I", str(INSTALLER), *args],
                          env=pkexec_env(), check=False)
    return done.returncode


def listed_shells(path: str = "/etc/shells") -> list[str]:
    """The shells of /etc/shells, without comments."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [line.strip() for line in f if line.strip() and not line.startswith("#")]
    except OSError:
        return []


def pkexec_env(env: dict[str, str] | None = None, shells: list[str] | None = None) -> dict[str, str]:
    """El entorno para pkexec, que se niega a correr si SHELL no está en
    /etc/shells (por ejemplo /usr/bin/fish cuando solo figura /bin/fish).
    El ayudante no usa ningún shell, así que basta uno de la lista."""
    env = dict(os.environ if env is None else env)
    shells = listed_shells() if shells is None else shells
    if shells and env.get("SHELL") not in shells:
        # Mejor /bin/sh; si no está, el primero de la lista
        env["SHELL"] = "/bin/sh" if "/bin/sh" in shells else shells[0]
    return env


class Helper:
    """El proceso ayudante y dos hilos que leen lo que dice."""

    def __init__(self, command: list[str]) -> None:
        self.lines: queue.Queue[str | None] = queue.Queue()
        # Lo que escriba en stderr (pkexec cuenta ahí por qué no corrió)
        self.stderr: list[str] = []
        env = pkexec_env() if command[:1] == ["pkexec"] else None
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, bufsize=1, env=env)
        threading.Thread(target=self._read, daemon=True).start()
        self.stderr_reader = threading.Thread(target=self._read_stderr, daemon=True)
        self.stderr_reader.start()

    def _read(self) -> None:
        # None marca el fin de la salida
        for line in self.process.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def _read_stderr(self) -> None:
        for line in self.process.stderr:
            if line.strip():
                self.stderr.append(line.strip())

    def send(self, line: str) -> None:
        try:
            self.process.stdin.write(line + "\n")
            self.process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            # Ya terminó
            pass

    def close(self) -> None:
        """Cerrar la entrada basta para que suelte los teclados."""
        try:
            self.process.stdin.close()
        except (BrokenPipeError, OSError):
            pass


def screen_scale(root) -> float:
    """Cuántas veces mayor que una pantalla de 96 dpi es esta (2 en una de
    192 dpi). Tk ya lo sabe por Xft.dpi o por el tamaño de la pantalla."""
    try:
        # tk scaling: píxeles por punto (1/72 de pulgada); winfo_fpixels
        # pasa por los milímetros de la pantalla y redondea (191,7 por 192)
        dpi = float(root.tk.call("tk", "scaling")) * 72
    except Exception:
        return 1.0
    # Nunca menos que 1: en una pantalla corriente, los tamaños de siempre
    return max(1.0, dpi / 96.0)


def fontconfig_dpi(dpi: float, family: str = "sans") -> float | None:
    """The dpi fontconfig gives a font when Tk offers DPI, or None if
    fontconfig can't be asked.

    A rule in fonts.conf may set the dpi for every font (to 96, say):
    then Xft draws Tk's sizes, which are in points, at that dpi."""
    import ctypes
    import ctypes.util

    name = ctypes.util.find_library("fontconfig")
    if not name:
        return None
    try:
        fc = ctypes.CDLL(name)
        fc.FcNameParse.restype = ctypes.c_void_p
        fc.FcNameParse.argtypes = [ctypes.c_char_p]
        fc.FcConfigSubstitute.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        fc.FcPatternGetDouble.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                                          ctypes.POINTER(ctypes.c_double)]
        fc.FcPatternDestroy.argtypes = [ctypes.c_void_p]
    except (OSError, AttributeError):
        return None
    # El mismo patrón que arma Xft: familia, tamaño en puntos y la dpi de Tk
    pattern = fc.FcNameParse(f"{family.replace(':', ' ')}:size=12:dpi={dpi:g}".encode())
    if not pattern:
        return None
    try:
        # FcMatchPattern = 0: las reglas que se aplican antes de buscar la fuente
        if not fc.FcConfigSubstitute(None, pattern, 0):
            return None
        value = ctypes.c_double()
        # FcResultMatch = 0
        if fc.FcPatternGetDouble(pattern, b"dpi", 0, ctypes.byref(value)) != 0:
            return None
        return value.value if value.value > 0 else None
    finally:
        fc.FcPatternDestroy(pattern)


def font_factor(root) -> float:
    """Por cuánto multiplicar los tamaños de las fuentes para que salgan al
    tamaño que Tk espera: 2 si fontconfig fija 96 dpi en una pantalla de 192."""
    from tkinter import font

    try:
        dpi = float(root.tk.call("tk", "scaling")) * 72
        family = str(font.nametofont("TkDefaultFont", root=root).actual("family"))
    except Exception:
        return 1.0
    drawn = fontconfig_dpi(dpi, family)
    if not drawn:
        return 1.0
    factor = dpi / drawn
    # Diferencias de redondeo (Xvfb da la pantalla en milímetros enteros) no cuentan
    return 1.0 if abs(factor - 1) < 0.05 else factor


def fit_fonts(root, factor: float) -> None:
    """Multiply the size of Tk's own fonts (TkDefaultFont and the rest) by FACTOR."""
    from tkinter import font

    if factor == 1.0:
        return
    for name in font.names(root):
        if not name.startswith("Tk"):
            continue
        f = font.nametofont(name, root=root)
        # Negativo = píxeles, positivo = puntos: los dos se multiplican igual
        f.configure(size=round(int(f.cget("size")) * factor))


def scalable_fonts(root) -> bool:
    """Whether this Tk draws scalable fonts (Xft), and not only the old X
    bitmap fonts, which stay tiny on a HiDPI screen."""
    from tkinter import font

    family = str(font.nametofont("TkDefaultFont").actual("family")).lower()
    # Sin Xft, Tk cae en la fuente de mapa de bits "fixed"
    return family not in ("fixed", "misc fixed") and bool(font.families(root))


class LockWindow:
    """The window: countdown, progress bar, and the two buttons."""

    def __init__(self, root, seconds: int, lap: int, command=helper_command, texts: Texts | None = None) -> None:
        import tkinter as tk
        from tkinter import font, ttk

        self.root = root
        self.seconds = seconds
        self.lap = lap
        self.command = command
        self.t = texts or Texts()
        self.countdown = Countdown()
        self.helper: Helper | None = None
        # starting, locked, releasing, done, failed
        self.state = "starting"
        self.names: list[str] = []
        self.errors: list[str] = []

        root.title(self.t("Lock keyboard"))
        root.protocol("WM_DELETE_WINDOW", self.unlock)
        root.attributes("-topmost", True)
        # Los tamaños en píxeles están pensados para 96 dpi y se multiplican
        # por la escala de la pantalla; las fuentes van en puntos, que Tk ya escala
        self.scale = screen_scale(root)
        px = self.px
        # Y si fontconfig dibuja las fuentes a otra dpi, se corrigen aquí
        self.font_factor = font_factor(root)
        fit_fonts(root, self.font_factor)
        root.minsize(px(460), px(300))
        # La barra de progreso, también más gruesa en HiDPI
        ttk.Style(root).configure("Lock.Horizontal.TProgressbar", thickness=px(14))

        frame = ttk.Frame(root, padding=px(24))
        frame.pack(fill="both", expand=True)

        # El reloj, bien grande para verlo de lejos
        big = font.nametofont("TkHeadingFont").copy()
        big.configure(size=round(72 * self.font_factor), weight="bold")
        self.clock = ttk.Label(frame, text=clock_text(seconds), font=big, anchor="center")
        self.clock.pack(fill="x")

        self.bar = ttk.Progressbar(frame, maximum=1.0, value=1.0, style="Lock.Horizontal.TProgressbar")
        self.bar.pack(fill="x", pady=(px(8), px(12)))

        self.status = ttk.Label(frame, text=self.t("Locking the keyboard…"), anchor="center",
                                justify="center", wraplength=px(420))
        self.status.pack(fill="x")
        self.detail = ttk.Label(frame, text="", anchor="center", justify="center", wraplength=px(420),
                                foreground="gray40")
        self.detail.pack(fill="x", pady=(px(4), px(16)))

        buttons = ttk.Frame(frame)
        buttons.pack()
        self.lap_button = ttk.Button(buttons, text=self.t("+{n} s", n=lap), command=self.add_lap,
                                     state="disabled")
        self.lap_button.pack(side="left", padx=px(6), ipadx=px(10), ipady=px(6))
        self.unlock_button = ttk.Button(buttons, text=self.t("Unlock now"), command=self.unlock)
        self.unlock_button.pack(side="left", padx=px(6), ipadx=px(10), ipady=px(6))
        self.tk = tk

    def px(self, n: float) -> int:
        """N pixels of a 96 dpi screen, in pixels of this one."""
        return round(n * self.scale)

    # --- arranque y vigilancia del ayudante ---

    def start(self) -> None:
        """Lanza el ayudante y empieza a escucharlo."""
        try:
            self.helper = Helper(self.command(self.seconds + MARGIN))
        except FileNotFoundError:
            self.fail(self.t("pkexec was not found: install polkit, or add yourself to the input group."))
            return
        self.root.after(TICK, self.tick)

    def tick(self) -> None:
        """Runs every TICK ms: reads the helper, moves the clock."""
        if self.helper:
            self.read_helper()
        if self.state == "locked":
            left = self.countdown.remaining()
            self.clock.configure(text=clock_text(left))
            self.bar.configure(value=self.countdown.fraction())
            if self.countdown.done():
                self.release()
        if self.state in ("starting", "locked", "releasing"):
            self.root.after(TICK, self.tick)

    def read_helper(self) -> None:
        while True:
            try:
                line = self.helper.lines.get_nowait()
            except queue.Empty:
                return
            if line is None:
                self.helper_ended()
                return
            self.handle(line)

    def handle(self, line: str) -> None:
        """Una línea del ayudante."""
        word, _, rest = line.partition(" ")
        if word == "device":
            # "device /dev/input/eventN Nombre del teclado"
            name = rest.partition(" ")[2] or rest
            if name not in self.names:
                self.names.append(name)
        elif word == "locked" and self.state == "starting":
            self.state = "locked"
            self.countdown.start(self.seconds)
            self.status.configure(text=self.t("The keyboard is locked. You can clean it now."))
            self.detail.configure(text=self.t("Locked: {names}", names=", ".join(self.names)))
            self.lap_button.configure(state="normal")
        elif word == "released":
            self.finish()
        elif word == "error":
            self.errors.append(rest)

    def helper_ended(self) -> None:
        """El ayudante terminó: bien, si ya soltó; si no, un fallo."""
        code = self.helper.process.wait()
        # Los mensajes de stderr, completos, antes de decidir
        self.helper.stderr_reader.join(timeout=1)
        self.errors.extend(self.helper.stderr)
        if self.state == "starting":
            if code in PKEXEC_CANCELLED and not self.errors:
                self.fail(self.t("Authorization was cancelled; the keyboard was not locked."))
            elif not self.names and not self.helper.stderr:
                # El ayudante corrió y no halló teclados (si pkexec falló, hay stderr)
                self.fail(self.t("No keyboard was found."))
            else:
                self.fail(self.t("The keyboard could not be locked."))
        elif self.state in ("locked", "releasing"):
            # Al salir, el núcleo suelta los teclados de todos modos
            self.finish()

    # --- botones ---

    def add_lap(self) -> None:
        """Otra vuelta: más tiempo, y el ayudante lo sabe."""
        if self.state != "locked":
            return
        self.countdown.add(self.lap)
        self.helper.send(f"deadline {self.countdown.remaining() + MARGIN:.0f}")
        self.clock.configure(text=clock_text(self.countdown.remaining()))

    def unlock(self) -> None:
        """Cancel: unlock at once (also the close box of the window)."""
        if self.state in ("starting", "locked"):
            self.release()
        elif self.state in ("done", "failed"):
            self.root.destroy()

    def release(self) -> None:
        if self.state == "starting" and self.helper:
            # Aún pide la contraseña: cerrar la entrada lo hace soltar si llega a tomar
            self.helper.close()
            try:
                self.helper.process.terminate()
            except PermissionError:
                # Already root after the password: the closed input is enough
                pass
            self.state = "done"
            self.root.destroy()
            return
        self.state = "releasing"
        self.lap_button.configure(state="disabled")
        if self.helper:
            self.helper.send("release")
            self.helper.close()

    def finish(self) -> None:
        if self.state == "done":
            return
        self.state = "done"
        self.clock.configure(text=clock_text(0))
        self.bar.configure(value=0)
        self.status.configure(text=self.t("Keyboard unlocked."))
        self.lap_button.configure(state="disabled")
        self.unlock_button.configure(text=self.t("Close"))
        # Se cierra sola al rato
        self.root.after(1500, self.root.destroy)

    def fail(self, message: str) -> None:
        self.state = "failed"
        self.status.configure(text=message)
        self.detail.configure(text="\n".join(self.errors))
        self.lap_button.configure(state="disabled")
        self.unlock_button.configure(text=self.t("Close"))


def set_icon(root) -> None:
    """The window's icon, from the SVG (Tk 9 reads SVG; older Tk can't)."""
    import tkinter as tk

    try:
        root.iconphoto(True, tk.PhotoImage(file=str(desktop.ICON)))
    except tk.TclError:
        # Sin ícono, pero la ventana sigue
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="py-lockkeyboard", description=DESCRIPTION)
    parser.add_argument("-s", "--seconds", type=seconds_arg, default=30,
                        help="how long the keyboard stays locked (default: 30)")
    parser.add_argument("-l", "--lap", type=seconds_arg,
                        help="seconds that the + button adds (default: the same as --seconds)")
    parser.add_argument("--list", action="store_true", help="list the keyboards that would be locked and the pointers left free, and exit")
    parser.add_argument("--install-helper", action="store_true",
                        help="install the helper as root, so that locking needs no password (asks for it once), "
                             "and a menu entry for this account")
    parser.add_argument("--uninstall-helper", action="store_true",
                        help="remove the installed helper, its polkit rule and the menu entry")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    if args.install_helper:
        packaged = installed_current(install.SYSTEM_HELPER)
        if packaged:
            # Con el RPM ya viene un ayudante al día: no hace falta otro
            print(f"py-lockkeyboard: the package's helper ({install.SYSTEM_HELPER}) is installed already.")
            code = 0
        elif installed_current(install.HELPER):
            # Ya está al día: sin contraseña, solo la entrada del menú
            print(f"py-lockkeyboard: the helper ({install.HELPER}) is up to date.")
            code = 0
        else:
            code = run_installer("install", str(GRABBER))
        if code == 0:
            # La entrada del menú no pide root: va en la carpeta del usuario
            for path in desktop.install():
                print(f"installed {path}")
            if packaged:
                # Same name as the package's entry: this one wins in the menu
                print("py-lockkeyboard: the menu entry now starts this copy instead of the package's; "
                      "--uninstall-helper gives the package's back.")
        return code
    if args.uninstall_helper:
        code = run_installer("uninstall")
        for path in desktop.uninstall():
            print(f"removed {path}")
        return code
    # Un ayudante instalado de otra versión sigue sirviendo, pero conviene ponerlo al día
    helper = installed_helper()
    if helper and not installed_current(helper):
        print("py-lockkeyboard: the installed helper is from another version; "
              "run py-lockkeyboard --install-helper to update it.", file=sys.stderr)

    if args.list:
        devices = grabber.scan()
        # Lo que se bloquearía, y los punteros, que quedan libres
        print("Locked:")
        for dev in grabber.keyboards(devices):
            print(f"  {dev.node}\t{dev.name}")
        print("Left free (pointers):")
        for dev in grabber.pointers(devices):
            print(f"  {dev.node}\t{dev.name}")
        return 0

    # Sin pkexec ni acceso directo no hay manera de bloquear
    if helper_command(0)[0] == "pkexec" and not shutil.which("pkexec"):
        print("py-lockkeyboard: pkexec was not found: install polkit, or add yourself to the input group.",
              file=sys.stderr)
        return 1

    import tkinter as tk

    # La clase de la ventana es la de StartupWMClass: así el escritorio la
    # junta con su entrada del menú y su ícono
    root = tk.Tk(className="py-lockkeyboard")
    set_icon(root)
    # Un Tk sin Xft (el del Python que baja uv, por ejemplo) no tiene
    # fuentes escalables: en HiDPI el texto sale diminuto
    if not scalable_fonts(root):
        print("py-lockkeyboard: this Tk has no scalable fonts (it was built without Xft), so the text "
              "may look tiny on a HiDPI screen; run it with the system's Python (python3-tkinter).",
              file=sys.stderr)
    window = LockWindow(root, args.seconds, args.lap or args.seconds)
    window.start()
    root.mainloop()
    return 0 if window.state == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
