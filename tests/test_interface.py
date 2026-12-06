"""Pruebas de los textos de la interfaz."""

from __future__ import annotations

import re
from pathlib import Path

from py_lockkeyboard import interface


def test_language_from_environment():
    assert interface.spanish({"LANG": "es_CO.UTF-8"})
    assert interface.spanish({"LANGUAGE": "es:en", "LANG": "en_US.UTF-8"})
    assert not interface.spanish({"LC_ALL": "en_US.UTF-8", "LANG": "es_CO.UTF-8"})
    assert not interface.spanish({})


def test_translation_with_values():
    t = interface.Texts(use_spanish=True)
    assert t("Unlock now") == "Desbloquear ya"
    assert t("+{n} s", n=15) == "+15 s"
    assert interface.Texts(use_spanish=False)("Unlock now") == "Unlock now"


def test_every_window_text_is_translated():
    # Cada t("...") de app.py tiene su traducción
    source = (Path(interface.__file__).parent / "app.py").read_text()
    used = set(re.findall(r'self\.t\(\s*"((?:[^"\\]|\\.)*)"', source))
    assert used
    assert used <= set(interface.SPANISH)
