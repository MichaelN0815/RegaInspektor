"""Fenster "Fehlerprotokoll": das Ende der Protokolle der CCU, mit Filter und zum Kopieren."""

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import constants as c, logfile, theme
from .search import TreeSearch
from .views import CopyTree, full_text, set_cell

_TITLE = "Fehlerprotokoll"
_HEADERS = ("Zeit", "Quelle", "Stufe", "Meldung")
L_TIME, L_SOURCE, L_LEVEL, L_TEXT = range(4)
_LEVELS = (("alle Stufen", logfile.OTHER), ("ab Warnung", logfile.WARNING), ("nur Fehler", logfile.ERROR))


class LogWindow(QWidget):
    """read(done, failed) liest die Protokolle und liefert False ohne Verbindung."""

    def __init__(self, read):
        super().__init__()
        self._read_logs = read
        self._ccu = ""
        self._job = None            # laufende Abfrage
        self._entries = []
        self._target = QLabel()
        self._state = QLabel()
        for label in (self._target, self._state):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self._button = QPushButton("Aktualisieren")
        self._button.setShortcut(theme.refresh_key())
        self._button.setToolTip(f"Protokolle neu lesen ({theme.key_text(theme.refresh_key())})")
        self._button.clicked.connect(self.reload)
        self.level_box = QComboBox()
        for label, weight in _LEVELS:
            self.level_box.addItem(label, weight)
        self.level_box.currentIndexChanged.connect(self._fill)
        header = theme.header()
        bar = QHBoxLayout(header)
        bar.addWidget(self._target)
        bar.addWidget(self._button)
        bar.addWidget(self.level_box)
        bar.addSpacing(c.LABEL_GAP)
        bar.addWidget(self._state, 1)

        self.entries_view = CopyTree(_HEADERS, select_rows=True)
        self.entries_view.setRootIsDecorated(False)
        for column, width in enumerate(c.LOG_COLUMNS):
            self.entries_view.setColumnWidth(column, width)
        self.entries_view.currentItemChanged.connect(lambda item, _: self._show_full(item))
        self.search = TreeSearch(self.entries_view, (L_TEXT, L_SOURCE, L_TIME), "Suchen: Meldung, Quelle, Zeit ...")
        self._full = QPlainTextEdit(readOnly=True)
        self._full.setPlaceholderText("Gewählte Meldung ungekürzt")
        self.update_font()
        self._split = QSplitter(Qt.Orientation.Vertical)
        self._split.addWidget(self.entries_view)
        self._split.addWidget(self._full)

        layout = QVBoxLayout(self)
        margins = layout.contentsMargins()
        layout.setContentsMargins(0, 0, 0, 0)       # die Kopfzeile reicht bis zum Rand
        layout.addWidget(header)
        body = QVBoxLayout()
        body.setContentsMargins(margins.left(), 0, margins.right(), margins.bottom())
        body.addWidget(self.search)
        body.addWidget(self._split)
        layout.addLayout(body, 1)
        self.resize(*c.LOG_SIZE)
        self._split.setSizes(c.LOG_SPLIT)
        self.set_ccu("")

    def update_font(self):
        self._full.setFont(theme.fixed_font())

    def layout_parts(self):
        """Wie MainWindow._layout_parts()."""
        columns = self.entries_view.header()
        return (("log_window", self.saveGeometry, self.restoreGeometry),
                ("log_split", self._split.saveState, self._split.restoreState),
                ("log_columns", columns.saveState, columns.restoreState))

    def set_ccu(self, name):
        if name != self._ccu:
            self.forget()
        self._ccu = name
        self.setWindowTitle(f"{_TITLE} - {name}" if name else _TITLE)
        self._target.setText(f"CCU: {name or 'keine'}")
        self._button.setEnabled(bool(name) and not self._job)
        if name and self.isVisible() and not self._entries:
            self.reload()

    def forget(self):
        """Was hier steht oder noch kommt, stammt von einer anderen CCU."""
        self._entries = []
        self._job = None
        self._fill()
        self._state.clear()

    def connection_lost(self, name):
        if name == self._ccu and self._job:
            self._finish("Verbindung getrennt")

    # --- Lesen ------------------------------------------------------------------------

    def reload(self):
        if self._job or not self._ccu:
            return
        job = self._job = object()

        def done(result):
            if job is self._job:
                self._entries, unreadable = result
                self._fill()
                missing = f", nicht lesbar: {', '.join(unreadable)}" if unreadable else ""
                self._finish(f"{len(self._entries)} Einträge{missing}")

        def failed(error):
            if job is self._job:
                self._finish(str(error))

        self._button.setEnabled(False)
        self._state.setText("liest ...")
        if not self._read_logs(done, failed):
            self._finish("nicht angemeldet")

    def _finish(self, text):
        self._job = None
        self._button.setEnabled(bool(self._ccu))
        self._state.setText(f"{datetime.now():%H:%M:%S}: {text}")

    def _fill(self):
        """Zeigt die Einträge der gewählten Stufe, die neuesten stehen unten."""
        self.search.forget()
        self.entries_view.clear()
        self._full.clear()
        items = []
        for entry in self._entries:
            if entry.weight <= self.level_box.currentData():
                item = QTreeWidgetItem([entry.time, entry.source, entry.level])
                set_cell(item, L_TEXT, entry.text)
                items.append(item)
        self.entries_view.addTopLevelItems(items)
        self.search.refresh()
        self.entries_view.scrollToBottom()

    def _show_full(self, item):
        self._full.setPlainText(full_text(item, L_TEXT) if item else "")
