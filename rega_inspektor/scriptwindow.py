"""Fenster "Skript testen": Skript ausführen, Ausgabe und Variablen zeigen."""

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase, QKeySequence, QTextCursor
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import constants as c, theme
from .jsonapi import ConnectionFailed
from .views import CopyTree, set_cell

_TITLE = "Skript testen"
_KEYS = "Ctrl+Return"
_HEADERS = ("Variable", "Typ", "Wert")
V_NAME, V_TYPE, V_VALUE = range(3)


class ScriptWindow(QWidget):
    """run(skript, done, failed) startet das Skript und liefert False ohne Verbindung."""

    def __init__(self, run):
        super().__init__()
        self._run_script = run
        self._ccu = ""
        self._running_on = ""       # CCU, auf der das Skript gerade läuft
        self._button = QPushButton("Ausführen")
        self._button.setShortcut(QKeySequence(_KEYS))
        shown = QKeySequence(_KEYS).toString(QKeySequence.SequenceFormat.NativeText)
        self._button.setToolTip(f"Skript prüfen und ausführen ({shown}).\nEin Skript kann Werte ändern und Geräte "
                                "schalten, auch wenn\n\"Schreiben erlauben\" aus ist.")
        self._button.clicked.connect(self._run)
        self._target = QLabel()
        self._state = QLabel()
        for label in (self._target, self._state):
            label.setTextFormat(Qt.TextFormat.PlainText)
        header = theme.header()
        bar = QHBoxLayout(header)
        bar.addWidget(self._target)
        bar.addWidget(self._button)
        bar.addSpacing(c.LABEL_GAP)
        bar.addWidget(self._state, 1)

        self._script = QPlainTextEdit()
        self._script.setPlaceholderText("Skript")
        self._output = QPlainTextEdit(readOnly=True)
        self._output.setPlaceholderText("Ausgabe")
        for edit in (self._script, self._output):
            edit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
            edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            edit.setTabStopDistance(c.TAB_CHARS * edit.fontMetrics().horizontalAdvance(" "))
        self._variables = CopyTree(_HEADERS, select_rows=False)
        self._variables.setRootIsDecorated(False)
        self._result_split = QSplitter()
        self._result_split.addWidget(self._output)
        self._result_split.addWidget(self._variables)
        self._split = QSplitter(Qt.Orientation.Vertical)
        self._split.addWidget(self._script)
        self._split.addWidget(self._result_split)

        layout = QVBoxLayout(self)
        margins = layout.contentsMargins()
        layout.setContentsMargins(0, 0, 0, 0)       # die Kopfzeile reicht bis zum Rand
        layout.addWidget(header)
        body = QVBoxLayout()
        body.setContentsMargins(margins.left(), 0, margins.right(), margins.bottom())
        body.addWidget(self._split)
        layout.addLayout(body, 1)
        self.resize(*c.SCRIPT_SIZE)
        self._split.setSizes(c.SCRIPT_SPLIT)
        self._result_split.setSizes(c.SCRIPT_SPLIT_RESULT)
        self.set_ccu("")

    def layout_parts(self):
        """Wie MainWindow._layout_parts()."""
        columns = self._variables.header()
        return (("script_window", self.saveGeometry, self.restoreGeometry),
                ("script_split", self._split.saveState, self._split.restoreState),
                ("script_split_result", self._result_split.saveState, self._result_split.restoreState),
                ("script_columns", columns.saveState, columns.restoreState))

    def set_ccu(self, name):
        self._ccu = name
        self.setWindowTitle(f"{_TITLE} - {name}" if name else _TITLE)
        self._target.setText(f"CCU: {name or 'keine'}")
        self._button.setEnabled(bool(name) and not self._running_on)

    def connection_lost(self, name):
        if name == self._running_on:
            self._finish("Verbindung getrennt, Ergebnis unbekannt")

    def _run(self):
        script = self._script.toPlainText()
        if self._running_on or not script.strip():
            return
        self._output.clear()
        self._variables.clear()
        self._running_on = self._ccu
        self._button.setEnabled(False)
        self._state.setText(f"läuft auf {self._ccu} ...")
        if not self._run_script(script, self._show, self._failed):
            self._finish("nicht angemeldet")

    def _finish(self, text):
        name, self._running_on = self._running_on, ""
        self._state.setText(f"{name}, {datetime.now():%H:%M:%S}: {text}")
        self.set_ccu(self._ccu)

    def _failed(self, error):
        if self._running_on:
            hint = "\nOb das Skript gelaufen ist, steht nicht fest." if isinstance(error, ConnectionFailed) else ""
            self._output.setPlainText(f"{error}{hint}")
            self._finish("Fehler")

    def _show(self, result):
        if result.error:
            self._output.setPlainText(result.error)
            self._finish("Syntaxfehler, nicht ausgeführt")
            self._go_to(result.row, result.column)
            return
        self._output.setPlainText(result.output)
        for name, kind, value in result.variables:
            item = QTreeWidgetItem([name, kind, ""])
            set_cell(item, V_VALUE, value)
            self._variables.addTopLevelItem(item)
        self._finish("ausgeführt" if result.complete else
                     "vorzeitig beendet (quit oder Laufzeitfehler), daher keine Variablen")

    def _go_to(self, row, column):
        """Setzt den Cursor an die Fehlerstelle, falls es sie noch gibt."""
        block = self._script.document().findBlockByNumber(row - 1)
        if row and block.isValid():
            cursor = QTextCursor(block)
            cursor.setPosition(block.position() + min(max(column - 1, 0), block.length() - 1))
            self._script.setTextCursor(cursor)
            self._script.setFocus()
