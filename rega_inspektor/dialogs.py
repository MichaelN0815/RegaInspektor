"""Dialoge: Verbindungen verwalten, Kennwort, Wert schreiben."""

import threading
from dataclasses import replace

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit,
    QListWidget, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout)

from . import constants as c, passwords, theme
from .discovery import find_ccus
from .jsonapi import CcuError, split_host
from .settings import CcuConfig


_SEARCH, _SEARCHING = "Im Netz suchen ...", "Suche läuft ..."


def _buttons(dialog, layout):
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    box.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout.addWidget(box)
    return box


class CcuDialog(QDialog):
    """Eine Verbindung anlegen oder ändern."""

    def __init__(self, parent, config, used_names):
        super().__init__(parent)
        self.setWindowTitle("CCU")
        self._used_names = used_names
        self._config = config or CcuConfig("", "")
        self.password = None        # None: nicht geändert
        self._name = QLineEdit(self._config.name)
        self._host = QLineEdit(self._config.host)
        self._host.setPlaceholderText("z.B. 192.168.1.10")
        self._https = theme.CheckBox("HTTPS verwenden")
        self._https.setChecked(self._config.https)
        self._user = QLineEdit(self._config.user)
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        if self._config.secret:
            self._password.setPlaceholderText("gespeichert, leer lassen = unverändert")
        self._store = theme.CheckBox("Kennwort verschlüsselt speichern")
        self._store.setToolTip("Lesen kann es nur dein Benutzerkonto auf diesem Rechner.")
        self._store.setChecked(bool(self._config.secret))
        if not passwords.can_store():
            self._store.setEnabled(False)
            self._store.setToolTip("Auf diesem System ist kein Schlüsselbund verfügbar.")
        form = QFormLayout()
        form.addRow("Name", self._name)
        form.addRow("IP-Adresse", self._host)
        form.addRow("", self._https)
        form.addRow("Benutzer", self._user)
        form.addRow("Kennwort", self._password)
        form.addRow("", self._store)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Der Benutzer braucht auf der CCU Administratorrechte."))
        _buttons(self, layout)

    def accept(self):
        host, https = self._host.text().strip(), self._https.isChecked()
        name = self._name.text().strip() or host
        try:
            split_host(host, https)
            if name in self._used_names:
                raise ValueError("Den Namen gibt es schon.")
        except ValueError as err:
            QMessageBox.warning(self, c.APP_TITLE, str(err))
            return
        typed = self._password.text()
        secret = self._config.secret if self._store.isChecked() else ""
        if typed:
            self.password = typed
            try:
                secret = passwords.store(typed) if self._store.isChecked() else ""
            except CcuError as err:
                secret = ""
                QMessageBox.warning(self, c.APP_TITLE, str(err))
        same_target = (host, https) == (self._config.host, self._config.https)
        self.config = replace(self._config, name=name, host=host, https=https,
                              user=self._user.text().strip(), secret=secret,
                              fingerprint=self._config.fingerprint if same_target else "")
        super().accept()


class CcuListDialog(QDialog):
    """Liste der Verbindungen."""

    _found = pyqtSignal(list)               # Ergebnis der Suche im Netz

    def __init__(self, parent, configs):
        super().__init__(parent)
        self.setWindowTitle("CCUs verwalten")
        self.configs = list(configs)
        self.passwords = {}
        self.secrets = {config.secret for config in configs}    # auch verworfene, zum Aufräumen
        self.renamed = {}
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(self._edit)
        column = QVBoxLayout()
        for text, slot in (("Neu ...", self._new), ("Bearbeiten ...", self._edit),
                           ("Entfernen", self._remove)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            column.addWidget(button)
        self._search_button = QPushButton(_SEARCHING)
        width = self._search_button.sizeHint().width()
        self._search_button.setText(_SEARCH)
        # feste Breite, sonst springen alle Knöpfe, wenn die Suche läuft
        self._search_button.setMinimumWidth(max(width, self._search_button.sizeHint().width()))
        self._search_button.clicked.connect(self._search)
        self._found.connect(self._show_found)
        column.insertWidget(0, self._search_button)
        column.addStretch()
        row = QHBoxLayout()
        row.addWidget(self._list, 1)
        row.addLayout(column)
        layout = QVBoxLayout(self)
        layout.addLayout(row)
        _buttons(self, layout)
        self._fill(0)

    def _fill(self, row):
        self._list.clear()
        self._list.addItems([f"{config.name}  ({config.host})" for config in self.configs])
        self._list.setCurrentRow(min(row, len(self.configs) - 1))

    def _search(self):
        self._search_button.setEnabled(False)
        self._search_button.setText(_SEARCHING)

        def work():
            try:
                found = find_ccus()
            except Exception:               # der Knopf muss auf jeden Fall wieder frei werden
                found = []
            try:
                self._found.emit(found)
            except RuntimeError:            # Dialog ist schon geschlossen
                pass

        threading.Thread(target=work, daemon=True).start()

    def _show_found(self, found):
        self._search_button.setText(_SEARCH)
        self._search_button.setEnabled(True)
        if not self.isVisible():
            return
        if not found:
            QMessageBox.information(
                self, c.APP_TITLE, "Es hat sich keine CCU gemeldet.\n\nGefunden werden nur CCUs im selben "
                "Netz. Blockiert eine Firewall Python, kommt auch nichts an.")
            return
        while found := self._add_found(found):
            pass

    def _add_found(self, found):
        """Trägt eine gefundene CCU ein. Liefert den Rest, leer nach Abbruch."""
        known = {config.host.partition(":")[0]: config.name for config in self.configs}
        texts = [f"{name or 'CCU'}  ({address})" + (f"  - schon eingetragen als {known[address]}"
                                                   if address in known else "") for address, name in found]
        text, ok = QInputDialog.getItem(self, c.APP_TITLE, "Gefundene CCUs, OK trägt sie ein:",
                                        texts, 0, False)
        if not ok:
            return []
        address, name = found[texts.index(text)]
        row = next((i for i, config in enumerate(self.configs)
                    if config.host.partition(":")[0] == address), None)
        self._open(row, None if row is not None else CcuConfig(name or address, address))
        return [entry for entry in found if entry[0] != address]

    def _open(self, row, preset=None):
        old = self.configs[row] if row is not None else None
        used = {config.name for config in self.configs if config is not old}
        dialog = CcuDialog(self, old or preset, used)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        config = dialog.config
        self.secrets.add(config.secret)
        if old is None:
            self.configs.append(config)
            row = len(self.configs) - 1
        else:
            self.configs[row] = config
            if old.name != config.name:
                self.renamed[old.name] = config.name
        if dialog.password is not None:
            self.passwords[config.name] = dialog.password
        self._fill(row)

    def _new(self):
        self._open(None)

    def _edit(self):
        if self._list.currentRow() >= 0:
            self._open(self._list.currentRow())

    def _remove(self):
        row = self._list.currentRow()
        if row >= 0:
            del self.configs[row]
            self._fill(row)


class ViewDialog(QDialog):
    """Farben, Schriftgröße, Zeilenhöhe. Jede Änderung ist sofort zu sehen: preview(schema, größe, prozent)."""

    def __init__(self, parent, scheme, size, percent, preview):
        super().__init__(parent)
        self.setWindowTitle("Ansicht")
        # bleibt gleich groß, sonst wandern die Pfeile unter dem Mauszeiger weg
        self.setStyleSheet(f"* {{ font-size: {size}pt; }}")
        self.scheme_box = QComboBox()
        for key, label in c.SCHEMES:
            self.scheme_box.addItem(label, key)
        self.scheme_box.setCurrentIndex(self.scheme_box.findData(scheme))
        self.size_box = self._spin_box(c.FONT_SIZES, size, " pt")
        self.row_box = self._spin_box(c.ROW_PERCENTS, percent, " %")
        self.row_box.setSingleStep(c.ROW_PERCENT_STEP)
        for signal in (self.scheme_box.currentIndexChanged, self.size_box.valueChanged,
                       self.row_box.valueChanged):
            signal.connect(lambda _: preview(self.scheme_box.currentData(), self.size_box.value(),
                                             self.row_box.value()))
        form = QFormLayout()
        form.addRow("Farben", self.scheme_box)
        form.addRow("Schriftgröße", self.size_box)
        form.addRow("Zeilenhöhe", self.row_box)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        standard = _buttons(self, layout).addButton("Standard", QDialogButtonBox.ButtonRole.ResetRole)
        standard.clicked.connect(self._reset)

    def _spin_box(self, limits, value, suffix):
        box = QSpinBox()
        box.setRange(*limits)
        box.setValue(value)
        box.setSuffix(suffix)
        box.setKeyboardTracking(False)          # erst nach der Eingabe, nicht nach jeder Ziffer
        return box

    def _reset(self):
        self.scheme_box.setCurrentIndex(0)
        self.size_box.setValue(theme.default_font_size())
        self.row_box.setValue(c.ROW_PERCENTS[0])


class WriteDialog(QDialog):
    """Neuen Wert für eine Eigenschaft eingeben."""

    def __init__(self, parent, title, name, value, choices, multiline):
        super().__init__(parent)
        self.setWindowTitle("Wert schreiben")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(title))
        if choices:
            self._edit = QComboBox()
            for key, text in choices:
                self._edit.addItem(f"{key}  ({text})" if text else key, key)
            self._edit.setCurrentIndex(max(0, self._edit.findData(value)))
        elif multiline:
            self._edit = QPlainTextEdit(value)
        else:
            self._edit = QLineEdit(value)
            self._edit.selectAll()
        form = QFormLayout()
        form.addRow("Bisher", QLabel(value[:c.CELL_PREVIEW_CHARS] or "(leer)"))
        form.addRow(name, self._edit)
        layout.addLayout(form)
        _buttons(self, layout)
        self.resize(480, self.sizeHint().height())

    def text(self):
        if isinstance(self._edit, QComboBox):
            return self._edit.currentData()
        if isinstance(self._edit, QPlainTextEdit):
            return self._edit.toPlainText()
        return self._edit.text()
