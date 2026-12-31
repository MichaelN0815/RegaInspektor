"""Kennwörter speichern, immer verschlüsselt und nur für den angemeldeten Benutzer.

Windows: DPAPI, der verschlüsselte Text steht in den Einstellungen.
macOS und Linux: Schlüsselbund des Systems über das Paket keyring, in den
Einstellungen steht nur ein Verweis darauf. Gibt es keinen Schlüsselbund, wird
nichts gespeichert.
"""

import base64
import sys
import uuid

from . import constants as c
from .jsonapi import CcuError

_IS_WINDOWS = sys.platform == "win32"
_REFERENCE = "keyring:"         # so beginnt ein Verweis in den Schlüsselbund


def _dpapi(function_name, data):
    """CryptProtectData/CryptUnprotectData: nur derselbe Windows-Benutzer kann lesen."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    ui_forbidden = 1
    function = getattr(ctypes.WinDLL("crypt32", use_last_error=True), function_name)
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    local_free = ctypes.WinDLL("kernel32").LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = Blob()
    if not function(ctypes.byref(source), None, None, None, None, ui_forbidden, ctypes.byref(target)):
        raise OSError(ctypes.get_last_error(), "DPAPI-Fehler")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        local_free(target.data)


def _keyring():
    """Der Schlüsselbund oder None. Ablagen im Klartext zählen nicht."""
    try:
        import keyring
        backend = keyring.get_keyring()
        backends = getattr(backend, "backends", [backend])
        safe = all(entry.priority >= 1 and "plaintext" not in type(entry).__name__.lower()
                   for entry in backends)
        return keyring if backends and safe else None
    except Exception:           # Paket fehlt oder der Dienst des Desktops antwortet nicht
        return None


def can_store():
    return _IS_WINDOWS or _keyring() is not None


def store(password):
    """Speichert ein Kennwort und liefert den Eintrag für die Einstellungen."""
    if not password:
        return ""
    try:
        if _IS_WINDOWS:
            return base64.b64encode(_dpapi("CryptProtectData", password.encode("utf-8"))).decode("ascii")
        entry = _REFERENCE + uuid.uuid4().hex
        _keyring().set_password(c.APP_NAME, entry, password)
        return entry
    except Exception as err:    # jede Ablage hat eigene Fehlerklassen
        raise CcuError(f"Das Kennwort ließ sich nicht speichern: {err}") from err


def load(secret):
    """Kennwort oder None, wenn es sich nicht (mehr) lesen lässt."""
    if not secret or secret.startswith(_REFERENCE) == _IS_WINDOWS:
        return None
    try:
        if _IS_WINDOWS:
            return _dpapi("CryptUnprotectData", base64.b64decode(secret)).decode("utf-8")
        return _keyring().get_password(c.APP_NAME, secret)
    except Exception:           # anderer Benutzer, gesperrter oder fehlender Schlüsselbund
        return None


def forget(secret):
    """Entfernt einen nicht mehr benutzten Eintrag aus dem Schlüsselbund."""
    if secret.startswith(_REFERENCE) and not _IS_WINDOWS:
        try:
            _keyring().delete_password(c.APP_NAME, secret)
        except Exception:       # schon weg oder nicht erreichbar
            pass
