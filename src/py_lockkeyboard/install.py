"""Instala el ayudante en el sistema, para bloquear sin contraseña.

Copia grabber.py a un archivo de root (HELPER) y pone una regla de polkit
(POLICY) que deja a la sesión activa correr ese archivo, y solo ese, por
pkexec sin pedir la contraseña. Corre como root (por pkexec), como archivo
suelto, sin importar nada del paquete.

Uso: install.py install GRABBER.py | install.py uninstall
"""

from __future__ import annotations

import os
import sys
import tempfile

HELPER = "/usr/local/libexec/py-lockkeyboard-grab"
POLICY = "/usr/share/polkit-1/actions/io.github.nivaca.lockkeyboard.policy"
ACTION = "io.github.nivaca.lockkeyboard.grab"
# The system's Python, not the one of a virtual environment
SHEBANG = "#!/usr/bin/python3 -I\n"

POLICY_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <vendor>py-lockkeyboard</vendor>
  <vendor_url>https://github.com/nivaca/py-lockkeyboard</vendor_url>
  <action id="{ACTION}">
    <description>Lock the keyboards for a while, to clean them</description>
    <message>Locking the keyboard requires authentication</message>
    <defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>yes</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">{HELPER}</annotate>
  </action>
</policyconfig>
"""


def helper_text(grabber_source: str) -> str:
    """El ayudante instalado: grabber.py con la línea de Python del sistema."""
    return SHEBANG + grabber_source


def write(path: str, text: str, mode: int) -> None:
    """Escribe de una vez (archivo temporal y rename), con sus permisos."""
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o755, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".py-lockkeyboard-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        # No dejar el temporal a medias
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def install(grabber: str, helper: str = HELPER, policy: str = POLICY) -> None:
    with open(grabber, encoding="utf-8") as f:
        source = f.read()
    write(helper, helper_text(source), 0o755)
    write(policy, POLICY_XML.replace(HELPER, helper), 0o644)


def uninstall(helper: str = HELPER, policy: str = POLICY) -> None:
    for path in (policy, helper):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) == 2 and args[0] == "install":
            install(args[1])
            print(f"installed {HELPER}\ninstalled {POLICY}")
        elif args == ["uninstall"]:
            uninstall()
            print(f"removed {HELPER}\nremoved {POLICY}")
        else:
            print("usage: install.py install GRABBER.py | install.py uninstall", file=sys.stderr)
            return 2
    except OSError as e:
        print(f"install.py: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
