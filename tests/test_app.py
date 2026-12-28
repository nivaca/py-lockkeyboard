"""Pruebas de la ventana, con un ayudante falso y una pantalla virtual (Xvfb)."""

from __future__ import annotations

import argparse
import ctypes
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from py_lockkeyboard import app
from py_lockkeyboard.interface import Texts

# Un ayudante falso: dice que bloqueó y anota lo que recibe
FAKE = textwrap.dedent("""
    import sys
    log = open(sys.argv[1], "a")
    if sys.argv[2] == "cancel":
        sys.exit(126)
    if sys.argv[2] == "shell":
        # Lo que dice pkexec cuando SHELL no está en /etc/shells
        print("The value for the SHELL variable was not found in the /etc/shells file", file=sys.stderr)
        sys.exit(127)
    print("device /dev/input/event9 Fake Keyboard", flush=True)
    print("locked 1", flush=True)
    for line in sys.stdin:
        log.write(line); log.flush()
        if line.strip() == "release":
            break
    print("released", flush=True)
""")


def display_works(number: int) -> bool:
    """Si Tk puede abrir una ventana en :NUMBER (en otro proceso, por si falla)."""
    probe = "import tkinter; tkinter.Tk().destroy()"
    try:
        done = subprocess.run([sys.executable, "-c", probe], env={**os.environ, "DISPLAY": f":{number}"},
                              capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def die_with_parent() -> None:
    """In the child, before Xvfb starts: the kernel stops it (SIGTERM) when
    the test process ends."""
    # PR_SET_PDEATHSIG = 1
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGTERM)


def start_xvfb(number: int, dpi: int = 96) -> subprocess.Popen | None:
    """Xvfb en :NUMBER, una vez que acepta ventanas; None si no llega a hacerlo.

    Tk no cierra su conexión a la pantalla hasta que el proceso termina,
    aunque se destruyan las ventanas; si Xvfb se para antes, Xlib aborta
    el proceso al salir ("XIO: fatal IO error") y las pruebas cuentan como
    fallidas. Por eso Xvfb vive hasta el final del proceso, y el núcleo lo
    para entonces."""
    # Con -dpi, la pantalla dice ese tamaño en milímetros: Tk y Xft lo leen de ahí
    xvfb = subprocess.Popen(["Xvfb", f":{number}", "-screen", "0", "1600x1200x24", "-dpi", str(dpi),
                             "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            preexec_fn=die_with_parent)
    end = time.monotonic() + 5
    while time.monotonic() < end and xvfb.poll() is None:
        if display_works(number):
            return xvfb
        time.sleep(0.1)
    xvfb.terminate()
    xvfb.wait()
    return None


def xvfb_display(dpi: int):
    """Un Xvfb en un número al azar, probado; (proceso, número) o skip."""
    if not shutil.which("Xvfb"):
        pytest.skip("Xvfb is not installed")
    for number in random.sample(range(100, 900), 4):
        xvfb = start_xvfb(number, dpi)
        if xvfb:
            return xvfb, number
    pytest.skip("Xvfb started, but no window could be opened on it")


@pytest.fixture(scope="module")
def hidpi_display():
    """A second display, at 192 dpi, as a HiDPI laptop screen: its number."""
    # Xvfb stays until the process ends (see start_xvfb)
    _, number = xvfb_display(192)
    yield number


@pytest.fixture(scope="module")
def display():
    """A display of its own, so that no window shows on the desktop.

    Copr's builder may run two builds side by side, and two Xvfb that take
    the same display number collide (Rawhide could not connect to :0, once):
    so a random number, checked with a real window, and other tries."""
    # Sin parar Xvfb aquí: lo para el núcleo cuando el proceso termina
    _, number = xvfb_display(96)
    old = os.environ.get("DISPLAY")
    os.environ["DISPLAY"] = f":{number}"
    yield number
    if old is None:
        del os.environ["DISPLAY"]
    else:
        os.environ["DISPLAY"] = old

@pytest.fixture
def fake(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    log = tmp_path / "log.txt"
    log.touch()
    return script, log


def make(fake, seconds=30, lap=30, mode="ok", screen=None):
    import tkinter as tk

    script, log = fake
    # SCREEN: otra pantalla (":N"), como la de 192 dpi
    root = tk.Tk(screenName=screen)
    window = app.LockWindow(root, seconds, lap, command=lambda deadline: [sys.executable, str(script), str(log), mode],
                            texts=Texts(use_spanish=False))
    window.start()
    return root, window


def pump(root, until, limit=5.0) -> None:
    """Corre el bucle de Tk hasta que se cumpla UNTIL."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            root.update()
        except Exception:
            # La ventana ya se cerró
            return
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def close(root) -> None:
    try:
        root.destroy()
    except Exception:
        pass


def test_lock_lap_and_unlock(display, fake):
    root, w = make(fake)
    try:
        pump(root, lambda: w.state == "locked")
        assert "Fake Keyboard" in w.detail.cget("text")
        assert w.clock.cget("text") in ("0:30", "0:29")
        w.lap_button.invoke()
        assert w.countdown.remaining() > 50
        w.unlock_button.invoke()
        pump(root, lambda: w.state == "done")
        assert w.status.cget("text") == "Keyboard unlocked."
    finally:
        close(root)
    sent = fake[1].read_text().split("\n")
    # La vuelta le dio al ayudante un plazo nuevo: lo que queda más el margen
    assert sent[0].startswith("deadline ") and 65 <= float(sent[0].split()[1]) <= 71
    assert sent[1] == "release"


def test_time_runs_out(display, fake):
    root, w = make(fake, seconds=1)
    try:
        pump(root, lambda: w.state == "done", limit=6)
        assert w.clock.cget("text") == "0:00"
    finally:
        close(root)
    assert "release" in fake[1].read_text()


def test_cancelled_password(display, fake):
    root, w = make(fake, mode="cancel")
    try:
        pump(root, lambda: w.state == "failed")
        assert "cancelled" in w.status.cget("text")
        assert str(w.lap_button.cget("state")) == "disabled"
    finally:
        close(root)


def test_pkexec_error_is_shown(display, fake):
    root, w = make(fake, mode="shell")
    try:
        pump(root, lambda: w.state == "failed")
        assert w.status.cget("text") == "The keyboard could not be locked."
        assert "/etc/shells" in w.detail.cget("text")
    finally:
        close(root)


def test_pkexec_env_fixes_unlisted_shell():
    shells = ["/bin/sh", "/bin/bash", "/bin/fish"]
    # /usr/bin/fish no figura, aunque /bin/fish sí
    assert app.pkexec_env({"SHELL": "/usr/bin/fish"}, shells)["SHELL"] == "/bin/sh"
    assert app.pkexec_env({}, shells)["SHELL"] == "/bin/sh"
    # A listed shell is kept, and so is everything else
    env = app.pkexec_env({"SHELL": "/bin/fish", "LANG": "es_CO.UTF-8"}, shells)
    assert env == {"SHELL": "/bin/fish", "LANG": "es_CO.UTF-8"}
    assert app.pkexec_env({"SHELL": "/x/zsh"}, ["/bin/zsh"])["SHELL"] == "/bin/zsh"
    # Sin /etc/shells no se toca nada
    assert app.pkexec_env({"SHELL": "/x/zsh"}, [])["SHELL"] == "/x/zsh"


def test_listed_shells(tmp_path):
    f = tmp_path / "shells"
    f.write_text("# comment\n/bin/sh\n\n/bin/bash\n")
    assert app.listed_shells(str(f)) == ["/bin/sh", "/bin/bash"]
    assert app.listed_shells(str(tmp_path / "missing")) == []


def test_window_grows_on_hidpi(display, hidpi_display, fake):
    """On a 192 dpi screen, sizes and fonts are twice those of a 96 dpi one."""
    sizes = {}
    for dpi, number in ((96, display), (192, hidpi_display)):
        root, w = make(fake, screen=f":{number}")
        try:
            root.update_idletasks()
            # La escala, el mínimo, el ancho del texto, lo que pide la ventana y el reloj
            sizes[dpi] = (w.scale, tuple(int(n) for n in root.minsize()),
                          int(str(w.status.cget("wraplength"))), root.winfo_reqwidth(),
                          root.winfo_reqheight(), w.clock.winfo_reqheight())
        finally:
            w.release()
            close(root)
    small, large = sizes[96], sizes[192]
    # Xvfb da la pantalla en milímetros enteros: de ahí la tolerancia
    assert small[0] == pytest.approx(1.0, abs=0.01) and large[0] == pytest.approx(2.0, rel=0.01)
    assert small[1] == (460, 300) and small[2] == 420
    assert large[1] == (pytest.approx(920, abs=4), pytest.approx(600, abs=4))
    assert large[2] == pytest.approx(840, abs=4)
    # Y lo que no fija el código: el texto y el reloj, que dependen de las fuentes
    for i in (3, 4, 5):
        assert large[i] == pytest.approx(2 * small[i], rel=0.1), (i, small, large)


# Un fonts.conf como el de muchos escritorios: el del sistema y, si se pide,
# la dpi fijada a 96 para todas las fuentes
FONTS_CONF = """<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>
  {rule}
</fontconfig>
"""
DPI_RULE = '<match target="pattern"><edit mode="assign" name="dpi"><double>96</double></edit></match>'

# Mide la ventana en otro proceso, pues fontconfig lee su configuración una sola vez
MEASURE = """
import sys, tkinter as tk
from py_lockkeyboard import app
root = tk.Tk()
w = app.LockWindow(root, 30, 30, command=lambda deadline: [sys.executable, "-c", ""])
root.update_idletasks()
print(w.font_factor, w.clock.winfo_reqheight(), w.status.winfo_reqheight())
root.destroy()
"""


def fontconfig_env(conf: Path) -> dict[str, str]:
    """El entorno con CONF como única configuración de fontconfig.

    /etc/fonts/fonts.conf also reads the user's own fonts.conf (which may
    set the dpi itself): so a home of its own, next to CONF."""
    cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return {**os.environ, "FONTCONFIG_FILE": str(conf), "HOME": str(conf.parent),
            "XDG_CONFIG_HOME": str(conf.parent / "config"), "XDG_CACHE_HOME": cache,
            "PYTHONPATH": str(Path(app.__file__).parent.parent)}


def measure(number: int, conf: Path) -> tuple[float, int, int]:
    env = {**fontconfig_env(conf), "DISPLAY": f":{number}"}
    done = subprocess.run([sys.executable, "-c", MEASURE], env=env, capture_output=True, text=True,
                          timeout=30)
    assert done.returncode == 0, done.stderr
    factor, clock, status = done.stdout.split()
    return float(factor), int(clock), int(status)


def test_fonts_fixed_when_fontconfig_sets_dpi(hidpi_display, tmp_path):
    """With fonts.conf setting 96 dpi, Xft drew the text at half size on a
    192 dpi screen; the window must make it up, and look as without the rule."""
    plain, fixed = tmp_path / "plain.conf", tmp_path / "fixed.conf"
    plain.write_text(FONTS_CONF.format(rule=""))
    fixed.write_text(FONTS_CONF.format(rule=DPI_RULE))
    factor_plain, clock_plain, status_plain = measure(hidpi_display, plain)
    factor_fixed, clock_fixed, status_fixed = measure(hidpi_display, fixed)
    assert factor_plain == 1.0
    assert factor_fixed == pytest.approx(2.0, rel=0.02)
    # El reloj y el texto, del mismo tamaño con la regla y sin ella
    assert clock_fixed == pytest.approx(clock_plain, rel=0.08)
    assert status_fixed == pytest.approx(status_plain, rel=0.15)


def test_fontconfig_dpi_follows_the_rule(tmp_path):
    conf = tmp_path / "fixed.conf"
    conf.write_text(FONTS_CONF.format(rule=DPI_RULE))
    probe = "from py_lockkeyboard import app; print(app.fontconfig_dpi(192), app.fontconfig_dpi(144, 'a:b'))"
    done = subprocess.run([sys.executable, "-c", probe], env=fontconfig_env(conf), capture_output=True,
                          text=True, timeout=30)
    if "None" in done.stdout:
        pytest.skip("fontconfig cannot be loaded")
    assert done.stdout.split() == ["96.0", "96.0"]
    plain = tmp_path / "plain.conf"
    plain.write_text(FONTS_CONF.format(rule=""))
    env = fontconfig_env(plain)
    done = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=30)
    assert done.stdout.split() == ["192.0", "144.0"]


def test_screen_scale_never_below_one():
    class Root:
        def __init__(self, dpi):
            # Solo lo que usa screen_scale: tk scaling, en píxeles por punto
            self.tk = self
            self.dpi = dpi

        def call(self, *args):
            assert args == ("tk", "scaling")
            return self.dpi / 72

    assert app.screen_scale(Root(72)) == 1.0
    assert app.screen_scale(Root(96)) == 1.0
    assert app.screen_scale(Root(144)) == 1.5
    assert app.screen_scale(Root(288)) == 3.0


def test_fonts_are_scalable(display):
    import tkinter as tk

    # El Tk de estas pruebas (el del sistema, con Xft) debe tenerlas
    root = tk.Tk()
    try:
        assert app.scalable_fonts(root)
    finally:
        root.destroy()


def test_helper_command_direct_or_pkexec(tmp_path):
    readable = tmp_path / "event0"
    readable.touch()
    direct = app.helper_command(40, [str(readable)])
    assert direct[0] == sys.executable and "-I" in direct and direct[-2:] == ["--deadline", "40"]
    assert app.helper_command(40, ["/nonexistent/event0"])[0] == "pkexec"
    # Sin teclados que mirar, también pkexec (el ayudante dirá qué pasa)
    assert app.helper_command(40, [])[0] == "pkexec"


def test_seconds_argument():
    assert app.seconds_arg("45") == 45
    for bad in ("0", "3601", "x"):
        with pytest.raises(argparse.ArgumentTypeError):
            app.seconds_arg(bad)
