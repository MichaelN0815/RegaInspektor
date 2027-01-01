"""Skripte als Datei lesen und schreiben, nach denselben Regeln wie im Skript-Editor von OpenCCU."""

import codecs
import re

from PyQt6.QtCore import QIODevice, QSaveFile

from . import constants as c

_BOMS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]")     # erlaubt sind Tab, LF, FF und CR


class ScriptFileError(Exception):
    """Meldung für den Benutzer."""


def decode(data):
    """Text einer Skriptdatei. Wirft ScriptFileError, wenn der Inhalt kein Text ist."""
    if len(data) > c.SCRIPT_FILE_MAX:
        raise ScriptFileError(f"Die Datei ist zu groß, erlaubt sind {c.SCRIPT_FILE_MAX // 1024} kB.")
    try:
        text = _decode(data)
    except UnicodeDecodeError:
        text = None
    if text is None or _CONTROL_RE.search(text):
        raise ScriptFileError("Die Datei enthält keinen lesbaren Text.")
    if not text.strip():
        raise ScriptFileError("Die Datei ist leer.")
    return text


def _decode(data):
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            return data[len(bom):].decode(encoding)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def read(path):
    try:
        with open(path, "rb") as file:
            data = file.read(c.SCRIPT_FILE_MAX + 1)
    except OSError as err:
        raise ScriptFileError(f"Die Datei lässt sich nicht lesen: {err.strerror}") from err
    return decode(data)


def write(path, text):
    """UTF-8 mit BOM, sonst zeigen manche Windows-Programme die Umlaute falsch an."""
    data = codecs.BOM_UTF8 + text.encode("utf-8")
    try:
        decode(data)
    except ScriptFileError as err:
        raise ScriptFileError(f"Nicht exportiert, der Import würde die Datei ablehnen:\n{err}") from err
    file = QSaveFile(path)          # ersetzt die alte Datei erst, wenn alles geschrieben ist
    if not (file.open(QIODevice.OpenModeFlag.WriteOnly) and file.write(data) == len(data) and file.commit()):
        raise ScriptFileError(f"Die Datei lässt sich nicht schreiben: {file.errorString()}")
