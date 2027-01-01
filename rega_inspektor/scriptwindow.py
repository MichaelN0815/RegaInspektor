"""Fenster "Skript testen": Skript ausführen, Ausgabe und Variablen zeigen."""

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, Qt
from PyQt6.QtGui import QKeySequence, QTextCursor
from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTreeWidgetItem,
    QVBoxLayout, QWidget)

from . import constants as c, scriptfile, theme
from .jsonapi import ConnectionFailed
from .views import CopyTree, set_cell

_TITLE = "Skript testen"
_KEYS = "Ctrl+Return"
_FILTERS = (f"HomeMatic-Skripte (*.{c.SCRIPT_SUFFIX})", "Alle Dateien (*)")
_HEADERS = ("Variable", "Typ", "Wert")
V_NAME, V_TYPE, V_VALUE = range(3)


class ScriptWindow(QWidget):
    """run(skript, done, failed) startet das Skript und liefert False ohne Verbindung."""

    def __init__(self, run):
        super().__init__()
        self._run_script = run
        self._ccu = ""
        self._running_on = ""       # CCU, auf der das Skript gerade läuft
        self.folder = ""            # Ordner der letzten Skriptdatei
        self._file_name = c.SCRIPT_NAME
        self._button = QPushButton("Ausführen")
        self._button.setShortcut(QKeySequence(_KEYS))
        shown = QKeySequence(_KEYS).toString(QKeySequence.SequenceFormat.NativeText)
        self._button.setToolTip(f"Skript prüfen und ausführen ({shown}).\nEin Skript kann Werte ändern und Geräte "
                                "schalten, auch wenn\n\"Schreiben erlauben\" aus ist.")
        self._button.clicked.connect(self._run)
        self._import_button = QPushButton("Import")
        self._import_button.setToolTip("Skript aus einer Datei laden, ersetzt den Inhalt")
        self._import_button.clicked.connect(self._import)
        export = QPushButton("Export")
        export.setToolTip("Skript als Datei speichern")
        export.clicked.connect(self._export)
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
        bar.addWidget(self._import_button)
        bar.addWidget(export)

        self._script = QPlainTextEdit()
        self._script.setPlaceholderText("Skript")
        self._output = QPlainTextEdit(readOnly=True)
        self._output.setPlaceholderText("Ausgabe")
        for edit in (self._script, self._output):
            edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.update_font()
        self.variables = CopyTree(_HEADERS, select_rows=False)
        self.variables.setRootIsDecorated(False)
        self._result_split = QSplitter()
        self._result_split.addWidget(self._output)
        self._result_split.addWidget(self.variables)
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

    def update_font(self):
        for edit in (self._script, self._output):
            edit.setFont(theme.fixed_font())
            edit.setTabStopDistance(c.TAB_CHARS * edit.fontMetrics().horizontalAdvance(" "))

    def layout_parts(self):
        """Wie MainWindow._layout_parts()."""
        columns = self.variables.header()
        return (("script_window", self.saveGeometry, self.restoreGeometry),
                ("script_split", self._split.saveState, self._split.restoreState),
                ("script_split_result", self._result_split.saveState, self._result_split.restoreState),
                ("script_columns", columns.saveState, columns.restoreState))

    def set_ccu(self, name):
        self._ccu = name
        self.setWindowTitle(f"{_TITLE} - {name}" if name else _TITLE)
        self._target.setText(f"CCU: {name or 'keine'}")
        self._update_buttons()

    def _update_buttons(self):
        self._button.setEnabled(bool(self._ccu) and not self._running_on)
        self._import_button.setEnabled(not self._running_on)    # das Ergebnis gehört zum jetzigen Skript

    def connection_lost(self, name):
        if name == self._running_on:
            self._finish("Verbindung getrennt, Ergebnis unbekannt")

    # --- Import und Export ----------------------------------------------------------

    def _ask_path(self, title, mode, accept, name=""):
        start = self.folder
        if not Path(start or "-").is_dir():         # noch keiner bekannt oder inzwischen gelöscht
            start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        dialog = QFileDialog(self, title, start)
        dialog.setAcceptMode(accept)
        dialog.setFileMode(mode)
        dialog.setNameFilters(_FILTERS)
        dialog.setDefaultSuffix(c.SCRIPT_SUFFIX)
        if name:
            dialog.selectFile(name)
        if not dialog.exec():
            return ""
        path = dialog.selectedFiles()[0]
        self.folder = str(Path(path).parent)
        return path

    def _import(self):
        path = self._ask_path("Skript importieren", QFileDialog.FileMode.ExistingFile,
                              QFileDialog.AcceptMode.AcceptOpen)
        if not path:
            return
        try:
            text = scriptfile.read(path)
        except scriptfile.ScriptFileError as err:
            self._message(QMessageBox.Icon.Warning, f"{Path(path).name}\n{err}", QMessageBox.StandardButton.Ok)
            return
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if self._is_changed() and self._message(
                QMessageBox.Icon.Question, "Das Skript wurde geändert. Trotzdem ersetzen?", yes | no) != yes:
            return
        cursor = QTextCursor(self._script.document())   # so holt Strg+Z das alte Skript zurück
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        self._script.moveCursor(QTextCursor.MoveOperation.Start)
        self._output.clear()
        self.variables.clear()
        self._file_done(path, "importiert")

    def _export(self):
        path = self._ask_path("Skript exportieren", QFileDialog.FileMode.AnyFile,
                              QFileDialog.AcceptMode.AcceptSave, f"{self._file_name}.{c.SCRIPT_SUFFIX}")
        if not path:
            return
        try:
            scriptfile.write(path, self._script.toPlainText())
        except scriptfile.ScriptFileError as err:
            self._message(QMessageBox.Icon.Warning, f"{Path(path).name}\n{err}", QMessageBox.StandardButton.Ok)
            return
        self._file_done(path, "exportiert")

    def _is_changed(self):
        return self._script.document().isModified() and bool(self._script.toPlainText().strip())

    def _file_done(self, path, text):
        self._script.document().setModified(False)
        self._file_name = Path(path).stem
        if not self._running_on:
            self._state.setText(f"{Path(path).name} {text}")

    def _message(self, icon, text, buttons):
        box = QMessageBox(icon, _TITLE, text, buttons, self)
        box.setTextFormat(Qt.TextFormat.PlainText)      # Dateinamen sind fremde Texte
        return box.exec()

    # --- Ausführen --------------------------------------------------------------------

    def _run(self):
        script = self._script.toPlainText()
        if self._running_on or not script.strip():
            return
        self._output.clear()
        self.variables.clear()
        self._running_on = self._ccu
        self._update_buttons()
        self._state.setText(f"läuft auf {self._ccu} ...")
        if not self._run_script(script, self._show, self._failed):
            self._finish("nicht angemeldet")

    def _finish(self, text):
        name, self._running_on = self._running_on, ""
        self._state.setText(f"{name}, {datetime.now():%H:%M:%S}: {text}")
        self._update_buttons()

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
            self.variables.addTopLevelItem(item)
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
