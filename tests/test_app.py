"""Pruebas de la ventana, con un ayudante falso y una pantalla virtual (Xvfb)."""

from __future__ import annotations

import argparse
import os
import random
import shutil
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


def start_xvfb(number: int) -> subprocess.Popen | None:
    """Xvfb en :NUMBER, una vez que acepta ventanas; None si no llega a hacerlo."""
    xvfb = subprocess.Popen(["Xvfb", f":{number}", "-screen", "0", "800x600x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 5
    while time.monotonic() < end and xvfb.poll() is None:
        if display_works(number):
            return xvfb
        time.sleep(0.1)
    xvfb.terminate()
    xvfb.wait()
    return None


@pytest.fixture(scope="module")
def display():
    """A display of its own, so that no window shows on the desktop.

    Copr's builder may run two builds side by side, and two Xvfb that take
    the same display number collide (Rawhide could not connect to :0, once):
    so a random number, checked with a real window, and other tries."""
    if not shutil.which("Xvfb"):
        pytest.skip("Xvfb is not installed")
    for number in random.sample(range(100, 900), 4):
        xvfb = start_xvfb(number)
        if xvfb:
            break
    else:
        pytest.skip("Xvfb started, but no window could be opened on it")
    old = os.environ.get("DISPLAY")
    os.environ["DISPLAY"] = f":{number}"
    yield
    xvfb.terminate()
    xvfb.wait()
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


def make(fake, seconds=30, lap=30, mode="ok"):
    import tkinter as tk

    script, log = fake
    root = tk.Tk()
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
