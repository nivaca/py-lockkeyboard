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
