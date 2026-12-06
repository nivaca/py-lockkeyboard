"""Pruebas del empaquetado: el RPM y el código deben nombrar las mismas rutas."""

from __future__ import annotations

import re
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
