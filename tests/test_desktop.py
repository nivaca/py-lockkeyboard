"""Pruebas de la entrada del menú para el código fuente, en una carpeta temporal."""

from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from py_lockkeyboard import desktop


def test_data_home():
    assert str(desktop.data_home({"XDG_DATA_HOME": "/x/data", "HOME": "/h"})) == "/x/data"
    assert str(desktop.data_home({"HOME": "/h"})) == "/h/.local/share"
    # Relative paths are ignored, as the XDG rules say
    assert str(desktop.data_home({"XDG_DATA_HOME": "rel", "HOME": "/h"})) == "/h/.local/share"


def test_quote():
    assert desktop.quote("/usr/bin/python3") == "/usr/bin/python3"
    assert desktop.quote("-m") == "-m"
    assert desktop.quote("/home/a b/python") == '"/home/a b/python"'
    assert desktop.quote('/x/"q"$') == '"/x/\\"q\\"\\$"'
    assert desktop.quote("/x/100%") == "/x/100%%"
    assert desktop.quote("/a b/100%") == '"/a b/100%%"'


def test_install_and_uninstall(tmp_path):
    command = ["/home/a b/.venv/bin/python", "-m", "py_lockkeyboard"]
    entry, icon = desktop.install(tmp_path, command)
    assert entry == tmp_path / "applications" / "io.github.nivaca.lockkeyboard.desktop"
    assert icon.read_bytes() == desktop.ICON.read_bytes()
    text = entry.read_text()
    assert 'Exec="/home/a b/.venv/bin/python" -m py_lockkeyboard' in text
    assert 'TryExec="/home/a b/.venv/bin/python"' in text
    # El resto, como el del RPM
    assert "Name[es]=Bloquear el teclado" in text
    assert "Icon=io.github.nivaca.lockkeyboard" in text
    assert "StartupWMClass=py-lockkeyboard" in text
    assert text.count("Exec=") == 2  # Exec y TryExec
    assert desktop.uninstall(tmp_path) == [entry, icon]
    assert not entry.exists() and not icon.exists()
    assert desktop.uninstall(tmp_path) == []


@pytest.mark.skipif(not shutil.which("desktop-file-validate"), reason="needs desktop-file-utils")
def test_entry_is_valid(tmp_path):
    entry, _ = desktop.install(tmp_path)
    done = subprocess.run(["desktop-file-validate", str(entry)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_default_command_runs_this_program():
    assert desktop.source_command() == [sys.executable, "-m", "py_lockkeyboard"]
    done = subprocess.run([*desktop.source_command(), "--version"], capture_output=True, text=True)
    assert done.returncode == 0 and "py-lockkeyboard" in done.stdout


@pytest.fixture
def no_root(monkeypatch, tmp_path):
    """--install-helper sin pkexec ni carpetas reales: lo que hace, anotado."""
    from py_lockkeyboard import app

    calls = []
    monkeypatch.setattr(app, "run_installer", lambda *a: calls.append(a) or 0)
    monkeypatch.setattr(desktop, "data_home", lambda env=None: tmp_path)
    return app, calls, tmp_path


def test_install_helper_writes_entry_with_the_package(no_root, monkeypatch, capsys):
    app, calls, data = no_root
    # El ayudante del RPM está al día: no se instala otro, pero sí la entrada
    monkeypatch.setattr(app, "installed_current", lambda path=None: path == app.install.SYSTEM_HELPER)
    assert app.main(["--install-helper"]) == 0
    assert calls == []
    assert desktop.entry_path(data).exists() and desktop.icon_path(data).exists()
    assert "instead of the package's" in capsys.readouterr().out


def test_install_helper_writes_entry_from_source(no_root, monkeypatch, capsys):
    app, calls, data = no_root
    # Sin RPM ni ayudante: pkexec instala el ayudante, y luego la entrada
    monkeypatch.setattr(app, "installed_current", lambda path=None: None)
    assert app.main(["--install-helper"]) == 0
    assert calls == [("install", str(app.GRABBER))]
    assert desktop.entry_path(data).exists()
    assert "instead of the package's" not in capsys.readouterr().out


def test_install_helper_failed_writes_nothing(no_root, monkeypatch):
    app, calls, data = no_root
    monkeypatch.setattr(app, "installed_current", lambda path=None: None)
    monkeypatch.setattr(app, "run_installer", lambda *a: 126)
    assert app.main(["--install-helper"]) == 126
    assert not desktop.entry_path(data).exists()


def test_uninstall_helper_removes_entry(no_root):
    app, calls, data = no_root
    desktop.install(data)
    assert app.main(["--uninstall-helper"]) == 0
    assert calls == [("uninstall",)]
    assert not desktop.entry_path(data).exists()
