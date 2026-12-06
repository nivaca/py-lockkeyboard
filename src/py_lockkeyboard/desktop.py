"""La entrada del menú (archivo .desktop) para quien corre el programa desde el código fuente.

El RPM trae la suya en /usr/share/applications; esta va en la carpeta del
usuario (~/.local/share/applications), con el mismo nombre, para que el menú
nunca muestre dos. Su Exec apunta al Python de este entorno, con -m.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP_ID = "io.github.nivaca.lockkeyboard"
HERE = Path(__file__).resolve().parent
# La entrada y el ícono, los mismos que instala el RPM
TEMPLATE = HERE / f"{APP_ID}.desktop"
ICON = HERE / f"{APP_ID}.svg"


def data_home(env: dict[str, str] | None = None) -> Path:
    """$XDG_DATA_HOME, or ~/.local/share."""
    env = os.environ if env is None else env
    value = env.get("XDG_DATA_HOME", "")
    # Una ruta relativa no vale, dice la norma XDG
    if value and os.path.isabs(value):
        return Path(value)
    return Path(env.get("HOME") or Path.home()) / ".local" / "share"


def entry_path(data: Path) -> Path:
    return data / "applications" / f"{APP_ID}.desktop"


def icon_path(data: Path) -> Path:
    return data / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"


def quote(arg: str) -> str:
    """Un argumento de Exec, entre comillas si hace falta (norma de .desktop)."""
    # % es especial en Exec: se dobla siempre, con comillas o sin ellas
    arg = arg.replace("%", "%%")
    if arg and not any(c in arg for c in ' \t\n"\'\\><~|&;$*?#()`='):
        return arg
    # Dentro de comillas se escapan ", `, $ y \
    escaped = "".join("\\" + c if c in '"`$\\' else c for c in arg)
    return '"' + escaped + '"'


def source_command() -> list[str]:
    """El comando que arranca este mismo programa: el Python de este entorno."""
    return [sys.executable, "-m", "py_lockkeyboard"]


def entry_text(command: list[str]) -> str:
    """La entrada del RPM con otro Exec (y TryExec, para que desaparezca del
    menú si el entorno se borra)."""
    lines = []
    for line in TEMPLATE.read_text(encoding="utf-8").splitlines():
        if line.startswith("Exec="):
            lines.append("Exec=" + " ".join(quote(a) for a in command))
            lines.append("TryExec=" + quote(command[0]))
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def refresh(data: Path) -> None:
    """Avisa al menú, si hay con qué (KDE se entera solo)."""
    tool = shutil.which("update-desktop-database")
    if tool:
        subprocess.run([tool, "-q", str(data / "applications")], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install(data: Path | None = None, command: list[str] | None = None) -> list[Path]:
    """Escribe la entrada y el ícono; devuelve sus rutas."""
    data = data_home() if data is None else data
    entry, icon = entry_path(data), icon_path(data)
    entry.parent.mkdir(parents=True, exist_ok=True)
    icon.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(entry_text(command or source_command()), encoding="utf-8")
    shutil.copyfile(ICON, icon)
    refresh(data)
    return [entry, icon]


def uninstall(data: Path | None = None) -> list[Path]:
    """Borra la entrada y el ícono; devuelve los que había."""
    data = data_home() if data is None else data
    removed = []
    for path in (entry_path(data), icon_path(data)):
        try:
            path.unlink()
            removed.append(path)
        except FileNotFoundError:
            pass
    if removed:
        refresh(data)
    return removed
