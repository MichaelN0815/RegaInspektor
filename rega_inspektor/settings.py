"""Einstellungen: unter Windows in HKEY_CURRENT_USER\\Software\\RegaInspektor, sonst am
üblichen Ort des Systems."""

import json
import sys
from dataclasses import asdict, dataclass

from PyQt6.QtCore import QSettings

from . import constants as c
from .jsonapi import split_host


@dataclass
class CcuConfig:
    name: str
    host: str
    https: bool = False
    user: str = "Admin"
    secret: str = ""            # Eintrag aus passwords.store(), leer = nicht gespeichert
    fingerprint: str = ""


class Settings:
    def __init__(self):
        if sys.platform == "win32":
            self._store = QSettings(rf"HKEY_CURRENT_USER\Software\{c.APP_NAME}",
                                    QSettings.Format.NativeFormat)
        else:
            self._store = QSettings(c.APP_NAME, c.APP_NAME)

    def get(self, key, default=None):
        value = self._store.value(key)
        return default if value is None else value

    def get_bool(self, key, default):
        return str(self.get(key, default)).lower() in ("true", "1")

    def get_int(self, key, default, limits):
        """Ganze Zahl innerhalb der Grenzen, sonst der Vorgabewert."""
        try:
            value = int(self.get(key, default))
        except (TypeError, ValueError):
            return default
        return value if limits[0] <= value <= limits[1] else default

    def set(self, key, value):
        self._store.setValue(key, value)

    def _get_json(self, key, default):
        try:
            value = json.loads(self.get(key, ""))
        except (TypeError, ValueError):
            return default
        return value if isinstance(value, type(default)) else default

    def load_ccus(self):
        """Verbindungen, defekte Einträge werden übergangen."""
        result = []
        for entry in self._get_json("ccus", []):
            try:
                config = CcuConfig(**entry)
                split_host(config.host, config.https)
                result.append(config)
            except (TypeError, ValueError, AttributeError):
                continue
        return result

    def save_ccus(self, configs):
        self.set("ccus", json.dumps([asdict(config) for config in configs]))

    def load_pins(self):
        """Beobachtete Objekte: {CCU-Name: [ID, ...]}."""
        pins = self._get_json("pins", {})
        return {name: {i for i in ids if isinstance(i, str) and i.isdigit()}
                for name, ids in pins.items() if isinstance(ids, list)}

    def save_pins(self, pins):
        self.set("pins", json.dumps({name: sorted(ids) for name, ids in pins.items() if ids}))

    def load_list_widths(self, columns):
        """Spaltenbreiten der Liste links: {Typ: [Breite, ...]}, defekte Einträge werden übergangen."""
        low, high = c.COLUMN_WIDTHS
        return {key: sizes for key, sizes in self._get_json("list_widths", {}).items()
                if isinstance(sizes, list) and len(sizes) == columns
                and all(isinstance(size, int) and low <= size <= high for size in sizes)}

    def save_list_widths(self, widths):
        self.set("list_widths", json.dumps(widths))

    def sync(self):
        self._store.sync()
