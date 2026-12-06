"""Pruebas de la instalación del ayudante, en carpetas temporales."""

from __future__ import annotations

import os
import stat
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from py_lockkeyboard import app, grabber, install

GRABBER = Path(grabber.__file__)


def installed(tmp_path):
    helper = tmp_path / "libexec" / "py-lockkeyboard-grab"
    policy = tmp_path / "actions" / "x.policy"
    install.install(str(GRABBER), str(helper), str(policy))
    return helper, policy


def test_install_writes_helper_and_rule(tmp_path):
    helper, policy = installed(tmp_path)
    text = helper.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n")
    assert text.endswith(GRABBER.read_text())
    assert stat.S_IMODE(helper.stat().st_mode) == 0o755
    assert stat.S_IMODE(policy.stat().st_mode) == 0o644
    # Nada de temporales a medias
    assert sorted(p.name for p in helper.parent.iterdir()) == [helper.name]


def test_rule_allows_only_the_helper(tmp_path):
    helper, policy = installed(tmp_path)
    root = ET.fromstring(policy.read_text())
    action = root.find("action")
    assert action.get("id") == install.ACTION
    # Sin contraseña solo en la sesión activa, y solo para ese archivo
    assert action.findtext("defaults/allow_active") == "yes"
    assert action.findtext("defaults/allow_any") == "auth_admin"
    assert action.findtext("defaults/allow_inactive") == "auth_admin"
    paths = [a.text for a in action.findall("annotate") if a.get("key") == "org.freedesktop.policykit.exec.path"]
    assert paths == [str(helper)]


def test_installed_helper_runs(tmp_path):
    helper, _ = installed(tmp_path)
    if not os.access("/usr/bin/python3", os.X_OK):
        return
    # Corre solo, con el Python del sistema
    done = subprocess.run([str(helper), "--help"], capture_output=True, text=True, check=False)
    assert done.returncode == 0 and "--deadline" in done.stdout


def test_uninstall(tmp_path):
    helper, policy = installed(tmp_path)
    install.uninstall(str(helper), str(policy))
    assert not helper.exists() and not policy.exists()
    # Twice is fine
    install.uninstall(str(helper), str(policy))


def test_main_usage():
    assert install.main([]) == 2
    assert install.main(["install"]) == 2


def test_app_uses_the_installed_helper(tmp_path):
    helper, _ = installed(tmp_path)
    missing = str(tmp_path / "missing")
    # Sin acceso a los teclados, pkexec con el ayudante instalado
    cmd = app.helper_command(40, ["/nonexistent/event0"], helpers=(missing, str(helper)))
    assert cmd == ["pkexec", str(helper), "--deadline", "40"]
    # Sin ayudante instalado, pkexec con Python y grabber.py (pide contraseña)
    cmd = app.helper_command(40, ["/nonexistent/event0"], helpers=(missing,))
    assert cmd[0] == "pkexec" and cmd[1] != str(helper) and cmd[-3].endswith("grabber.py")


def test_current_helper_comes_first(tmp_path):
    old, _ = installed(tmp_path / "a")
    new, _ = installed(tmp_path / "b")
    old.write_text(old.read_text() + "# old\n")
    assert app.installed_helper((str(old), str(new))) == str(new)
    # Si ninguno está al día, el primero sirve igual
    new.write_text(new.read_text() + "# old\n")
    assert app.installed_helper((str(old), str(new))) == str(old)
    assert app.installed_helper((str(tmp_path / "missing"),)) is None


def test_policy_for_the_package():
    text = install.policy_xml(install.SYSTEM_ACTION, install.SYSTEM_HELPER)
    action = ET.fromstring(text).find("action")
    assert action.get("id") == install.SYSTEM_ACTION
    assert install.SYSTEM_HELPER in text and install.HELPER not in text
    # Otro nombre de archivo y otra acción que los de --install-helper
    assert install.SYSTEM_POLICY != install.POLICY and install.SYSTEM_ACTION != install.ACTION


def test_installed_version_check(tmp_path):
    helper, _ = installed(tmp_path)
    assert app.installed_current(str(helper)) is True
    helper.write_text(helper.read_text() + "# old\n")
    assert app.installed_current(str(helper)) is False
    assert app.installed_current(str(tmp_path / "missing")) is None
