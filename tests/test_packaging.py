"""Pruebas del empaquetado: el RPM y el código deben nombrar las mismas rutas."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from py_lockkeyboard import __version__, install

ROOT = Path(__file__).resolve().parent.parent
SPEC = (ROOT / "packaging" / "py-lockkeyboard.spec.in").read_text()


def test_spec_installs_the_helper_where_the_app_looks():
    # %{_libexecdir} es /usr/libexec en Fedora
    assert install.SYSTEM_HELPER == "/usr/libexec/py-lockkeyboard-grab"
    assert "%{_libexecdir}/py-lockkeyboard-grab" in SPEC
    assert install.SHEBANG.strip() in SPEC
    assert install.SYSTEM_ACTION in SPEC
    assert Path(install.SYSTEM_POLICY).name in SPEC


def test_versions_agree():
    project = (ROOT / "pyproject.toml").read_text()
    assert re.search(rf'^version = "{re.escape(__version__)}"', project, re.M)
    for changelog in ("CHANGELOG.md", "CHANGELOG_es.md"):
        assert f"## {__version__} " in (ROOT / changelog).read_text()
    assert f"# py-lockkeyboard {__version__}:" in (ROOT / "docs" / "DESCRIPCIÓN_es.md").read_text()


def test_launcher_and_desktop_entry():
    launcher = (ROOT / "packaging" / "py-lockkeyboard").read_text()
    assert "/usr/share/py-lockkeyboard" in launcher and "-m py_lockkeyboard" in launcher
    desktop = (ROOT / "src" / "py_lockkeyboard" / "io.github.nivaca.lockkeyboard.desktop").read_text()
    assert "Exec=py-lockkeyboard" in desktop and "Icon=io.github.nivaca.lockkeyboard" in desktop


def test_source_files_keep_non_ascii_names():
    # El tarball debe llevar docs/DESCRIPCIÓN_es.md, con su Ó
    import sys

    import pytest

    # En rpmbuild (y en Copr) las fuentes no son un repositorio de git
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")

    sys.path.insert(0, str(ROOT / "tools"))
    import build_rpm

    files = build_rpm.source_files()
    assert "docs/DESCRIPCIÓN_es.md" in files
    assert "src/py_lockkeyboard/grabber.py" in files


def test_published_key_shows_the_right_addresses():
    """The key attached to releases is packaging/'s: nivaca@fastmail.com first, and no other address."""
    import subprocess

    import pytest

    sys.path.insert(0, str(ROOT / "tools"))
    import build_rpm

    # Sin gpg no hay cómo leer la clave
    shown = subprocess.run(["gpg", "--batch", "--with-colons", "--show-keys", str(build_rpm.PUBLIC_KEY)],
                           capture_output=True, text=True)
    if shown.returncode != 0:
        pytest.skip("gpg cannot read the key")
    assert f"fpr:::::::::{build_rpm.SIGNING_KEY}:" in shown.stdout
    build_rpm.check_identities(shown.stdout)
    # Y una identidad con otra dirección se rechaza
    with pytest.raises(SystemExit):
        build_rpm.check_identities("uid:u::1::x::::Someone <other@example.org>:\n")
    with pytest.raises(SystemExit):
        build_rpm.check_identities("pub:u:255:22:X:1:::u:::scESC:\n")
    # Proton sola, o primero, ya no basta
    with pytest.raises(SystemExit):
        build_rpm.check_identities("uid:u::1::x::::N V <nicolasvaughan@proton.me>:\n"
                                   "uid:u::1::x::::N V <nivaca@fastmail.com>:\n")
