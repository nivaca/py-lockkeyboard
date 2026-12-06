"""Textos de la interfaz, en inglés y en español.

Las claves son los textos ingleses; el español se elige por las variables
de idioma del sistema (LANGUAGE, LC_ALL, LC_MESSAGES, LANG).
"""

from __future__ import annotations

import os

SPANISH = {
    "Lock keyboard": "Bloquear el teclado",
    "Locking the keyboard…": "Bloqueando el teclado…",
    "The keyboard is locked. You can clean it now.": "El teclado está bloqueado. Ya puede limpiarlo.",
    "Locked: {names}": "Bloqueado: {names}",
    "Unlock now": "Desbloquear ya",
    "+{n} s": "+{n} s",
    "Close": "Cerrar",
    "Keyboard unlocked.": "Teclado desbloqueado.",
    "Authorization was cancelled; the keyboard was not locked.":
        "Se canceló la autorización; el teclado no se bloqueó.",
    "The keyboard could not be locked.": "No se pudo bloquear el teclado.",
    "No keyboard was found.": "No se encontró ningún teclado.",
    "pkexec was not found: install polkit, or add yourself to the input group.":
        "No se encontró pkexec: instale polkit o entre en el grupo input.",
}


def spanish(env: dict[str, str] | None = None) -> bool:
    """Si el sistema pide español."""
    env = os.environ if env is None else env
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = env.get(name, "")
        if value:
            # LANGUAGE puede traer varios: es:en
            return value.split(":")[0].lower().startswith("es")
    return False


class Texts:
    """Translates the English texts of the window."""

    def __init__(self, use_spanish: bool | None = None) -> None:
        self.table = SPANISH if (spanish() if use_spanish is None else use_spanish) else {}

    def __call__(self, text: str, **values) -> str:
        return self.table.get(text, text).format(**values)
