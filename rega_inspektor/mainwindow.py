"""Hauptfenster."""

import html
import sqlite3
from collections import deque

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget)

from . import __version__, catalog, constants as c, passwords, theme
from .dialogs import CcuListDialog, ViewDialog, WriteDialog
from .history import HistoryStore, history_path
from .jsonapi import CcuError, CertificateChanged, ConnectionFailed, LoginFailed
from .logwindow import LogWindow
from .rega import Property, time_and_text, value_text, with_unit
from .scriptwindow import ScriptWindow
from .search import TreeSearch
from .session import CcuSession, NOTE, now_text
from .settings import Settings
from .views import (
    CopyTable, CopyTree, HistoryFilter, HistoryModel, PropertyItem, PropertyTree, full_text, set_cell, set_hint)

ROLE_INFO = Qt.ItemDataRole.UserRole        # ObjectInfo in der Liste links
ROLE_LOADED = Qt.ItemDataRole.UserRole + 1  # Zweig ist geladen
ROLE_PROP = Qt.ItemDataRole.UserRole        # Property rechts

LIST_HEADERS = ("Name", "State", "Zeitstempel", "ID", "Typ", "Information")
L_NAME, L_STATE, L_TIME, L_ID, L_TYPE, L_INFO = range(6)
BASE_WIDTHS = ""            # Schlüssel der Ausgangsbreiten in _list_widths
PROP_HEADERS = ("Eigenschaft", "Wert", "Klartext / Zeit")
P_NAME, P_VALUE, P_TEXT = range(3)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{c.APP_TITLE} {__version__}")
        self.settings = Settings()
        self.configs = self.settings.load_ccus()
        self.pins = self.settings.load_pins()
        self.passwords = {}         # nur im Speicher
        self._rejected = set()      # CCUs, deren Anmeldung abgelehnt wurde
        self.sessions = {}
        self.names = {}             # {(CCU, ID): ObjectInfo} für die Historie
        self.current = None         # angezeigtes Objekt: ObjectInfo
        self.selection_ids = []     # Datenpunkte der Auswahl für das Abo
        self.back = []              # vorher angezeigte IDs
        self._details_job = None    # laufende Abfrage der Eigenschaften
        self._live_props = {}       # {ID: Zeilen rechts, die den Wert zeigen}
        self._items = {}            # {ID: Zeilen links}
        self._shown_list = ()       # (CCU, Typ) der Liste links
        self._list_widths = {}      # {Typ: Spaltenbreiten links}, BASE_WIDTHS für noch nicht gezeigte Typen
        self._widths_type = ""      # Typ, zu dem die jetzigen Breiten gehören
        self._expanded_ids = set()
        self._current_id = ""
        self._list_token = object() # neu mit jedem Aufbau der Liste
        self._to_load = None        # Warteschlange beim Nachladen für die Suche
        self.systems = {}           # {CCU: Rega.system_info()}
        saved = self.settings.get("scheme")
        self.scheme = saved if saved in dict(c.SCHEMES) else c.SCHEMES[0][0]
        theme.set_scheme(self.scheme)
        QApplication.styleHints().colorSchemeChanged.connect(self._system_scheme_changed)
        # vor dem Aufbau, sonst behalten Knöpfe und Beschriftungen die alte Größe
        theme.set_font_size(self.settings.get_int("font_size", theme.default_font_size(), c.FONT_SIZES))
        self._build_ui()
        self._restore()
        self._open_history()
        self._fill_ccus(self.settings.get("ccu", ""))

    # --- Aufbau -------------------------------------------------------------------

    def _build_ui(self):
        self.ccu_box = QComboBox()
        self.ccu_box.setMinimumWidth(140)
        self.ccu_box.activated.connect(self._ccu_changed)
        manage = QPushButton("CCUs verwalten ...")
        manage.setToolTip("CCUs eintragen, ändern, entfernen oder im Netz suchen")
        manage.clicked.connect(self._manage_ccus)
        self.type_box = QComboBox()
        for label, key, _ in catalog.CATEGORIES:
            self.type_box.addItem(label, key)
        self.type_box.setMaxVisibleItems(len(catalog.CATEGORIES))
        self.type_box.activated.connect(self.reload)
        refresh = QPushButton("Aktualisieren")
        refresh.setShortcut(theme.refresh_key())
        refresh.setToolTip(f"Liste und Eigenschaften neu lesen ({theme.key_text(theme.refresh_key())})")
        refresh.clicked.connect(self._refresh)
        script = QPushButton("Skript testen ...")
        script.setToolTip("Skript auf der gewählten CCU ausführen, zeigt Ausgabe und Variablen")
        script.clicked.connect(self._show_script_window)
        self.script_window = ScriptWindow(self._run_script)
        self.script_window.folder = str(self.settings.get("script_folder", ""))
        log = QPushButton("Fehlerprotokoll ...")
        log.setToolTip("Die letzten Meldungen aus dem Protokoll der gewählten CCU")
        log.clicked.connect(self._show_log_window)
        self.log_window = LogWindow(lambda done, failed: self._submit(None, lambda rega: rega.read_logs(), done, failed,
                                                                      always=True))
        self.live_box = theme.CheckBox("Live mit Historie")
        self.live_box.setToolTip("Auswahl und beobachtete Objekte abonnieren und mitschreiben.\n"
                                 "Ist nach jedem Start aus.")
        self.live_box.toggled.connect(self._live_toggled)
        self.write_box = theme.CheckBox("Schreiben erlauben")
        self.write_box.setToolTip("Doppelklick auf eine schreibbare Eigenschaft (*) ändert sie.\n"
                                  "Ist nach jedem Start aus.")
        self.write_box.toggled.connect(self._mark_writable)
        header = theme.header()
        rows = QVBoxLayout(header)
        bar = QHBoxLayout()
        rows.addLayout(bar)
        for widget in (QLabel("CCU"), self.ccu_box, manage, QLabel("Typ"), self.type_box, refresh):
            bar.addWidget(widget)
        bar.addStretch()
        bar.addWidget(script)
        bar.addWidget(log)
        view = QPushButton("Ansicht ...")
        view.setToolTip("Farben, Schriftgröße und Zeilenhöhe")
        view.clicked.connect(self._change_view)
        bar.addWidget(view)
        about = QPushButton("Info")
        about.clicked.connect(self._about)
        bar.addWidget(about)

        self.system_label = QLabel()
        self.system_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.system_label.setTextFormat(Qt.TextFormat.PlainText)
        rows.addWidget(self.system_label)

        self.tree = CopyTree(LIST_HEADERS, select_rows=True)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.tree.itemExpanded.connect(self._expand)
        self.tree.itemDoubleClicked.connect(lambda item, _: item.setExpanded(not item.isExpanded()))
        self.tree.currentItemChanged.connect(lambda *_: self._select_timer.start())
        self.tree.extra_actions = self._list_actions
        self._select_timer = QTimer(self, singleShot=True, interval=c.SELECTION_DELAY_MS)
        self._select_timer.timeout.connect(self._selection_changed)
        self._reread_timer = QTimer(self, singleShot=True, interval=c.LIVE_REREAD_MS)
        self._reread_timer.timeout.connect(self._reread)
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        self.list_search = TreeSearch(self.tree, (L_NAME, L_ID, L_TYPE, L_INFO),
                                      "Suchen: Name, ID, Typ, Adresse, Datenpunkt ...")
        self.list_search.text_changed.connect(self._load_for_search)
        column.addWidget(self.list_search)
        column.addWidget(self.tree)

        self.back_button = QPushButton("Zurück")
        self.back_button.setEnabled(False)
        self.back_button.clicked.connect(self._go_back)
        self.title = QLabel()
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setMinimumWidth(c.TITLE_MIN_WIDTH)   # sonst drückt ein langer Name die Liste zusammen
        id_button = QPushButton("ID öffnen ...")
        id_button.clicked.connect(self._open_id)
        head = QHBoxLayout()
        head.addWidget(self.back_button)
        head.addWidget(self.title, 1)
        head.addWidget(self.live_box)
        head.addWidget(self.write_box)
        head.addWidget(id_button)
        self.props = PropertyTree(PROP_HEADERS)
        self.props.itemDoubleClicked.connect(self._prop_activated)
        self.props.currentItemChanged.connect(lambda *_: self._show_full_value())
        self.props.extra_actions = self._prop_actions
        top = QWidget()
        column = QVBoxLayout(top)
        column.setContentsMargins(0, 0, 0, 0)
        self.prop_search = TreeSearch(self.props, (P_NAME, P_VALUE, P_TEXT),
                                      "Suchen: Eigenschaft, Wert, Klartext ...")
        self.props.header().sectionClicked.connect(lambda _: self.prop_search.refresh_later())
        column.addLayout(head)
        column.addWidget(self.prop_search)
        column.addWidget(self.props)

        self.value_view = QPlainTextEdit(readOnly=True)
        self.history_model = HistoryModel()
        self.history_filter = HistoryFilter(self.history_model)
        self.history_view = CopyTable()
        self.history_view.setModel(self.history_filter)
        self.only_selection = theme.CheckBox("Nur gewähltes Objekt")
        self.only_selection.setToolTip("Zeigt nur Einträge zu dem Objekt, das links gewählt ist.\n"
                                       "Bei Gerät und Kanal: zu allen seinen Datenpunkten.")
        self.only_selection.toggled.connect(self._update_history_filter)
        clear = QPushButton("Historie leeren")
        clear.clicked.connect(self._clear_history)
        row = QHBoxLayout()
        self.record_label = QLabel()
        self.record_label.setWordWrap(True)     # sonst drückt langer Text die Liste zusammen
        row.addWidget(self.only_selection)
        row.addSpacing(c.LABEL_GAP)
        row.addWidget(self.record_label, 1)
        pinned = QPushButton("Beobachtete Objekte")
        pinned.setToolTip("Zeigt links die Liste der dauerhaft beobachteten Objekte")
        pinned.clicked.connect(self._show_pinned)
        row.addWidget(pinned)
        row.addWidget(clear)
        history = QWidget()
        column = QVBoxLayout(history)
        column.setContentsMargins(0, 4, 0, 0)
        column.addLayout(row)
        column.addWidget(self.history_view)
        self.tabs = QTabWidget()
        self.tabs.addTab(history, "Historie")
        self.tabs.addTab(self.value_view, "Voller Wert")

        self.right_split = QSplitter(Qt.Orientation.Vertical)
        self.right_split.addWidget(top)
        self.right_split.addWidget(self.tabs)
        self.right_split.setStretchFactor(0, 2)
        self.right_split.setStretchFactor(1, 1)
        self.main_split = QSplitter()
        self.main_split.addWidget(left)
        self.main_split.addWidget(self.right_split)
        self.main_split.setStretchFactor(0, 2)
        self.main_split.setStretchFactor(1, 3)
        central = QWidget()
        layout = QVBoxLayout(central)
        margins = layout.contentsMargins()
        layout.setContentsMargins(0, 0, 0, 0)       # die Kopfzeile reicht bis zum Rand
        layout.addWidget(header)
        body = QVBoxLayout()
        body.setContentsMargins(margins.left(), 0, margins.right(), margins.bottom())
        body.addWidget(self.main_split)
        layout.addLayout(body, 1)
        self.setCentralWidget(central)
        self.live_label = QLabel("Live aus")
        self.connection_label = QLabel()
        self.statusBar().addWidget(self.connection_label, 1)
        self.statusBar().addPermanentWidget(self.live_label)

    def _about(self):
        box = QMessageBox(self)
        box.setWindowTitle(c.APP_TITLE)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(f"<b>{c.APP_TITLE} {__version__}</b><br><a href=\"{c.REPO_URL}\">{c.REPO_URL}</a>")
        box.setInformativeText("Copyright (C) 2026 MichaelN0815<br><br>Freie Software unter der GNU GPL, Version 3 "
                               "oder neuer: nutzen, ändern und weitergeben ist erlaubt, der Quelltext muss dabei "
                               "offen bleiben. Ohne jede Gewährleistung. Einzelheiten stehen in den Dateien "
                               "LICENSE und NOTICE.")
        box.exec()

    # --- Ansicht --------------------------------------------------------------------

    def _apply_view(self, size, percent):
        self.row_percent = percent
        theme.set_font_size(size)
        self.value_view.setFont(theme.fixed_font())
        self.script_window.update_font()
        self.log_window.update_font()
        for view in (self.tree, self.props, self.history_view, self.script_window.variables,
                     self.log_window.entries_view):
            view.set_row_percent(percent)

    def _set_scheme(self, scheme):
        if scheme != self.scheme:
            self.scheme = scheme
            theme.set_scheme(scheme)

    def _system_scheme_changed(self):
        if self.scheme == c.SCHEMES[0][0]:
            theme.set_scheme(self.scheme)

    def _change_view(self):
        old = self.scheme, theme.font_size(), self.row_percent
        headers = (self.tree.header(), self.props.header(), self.history_view.horizontalHeader(),
                   self.script_window.variables.header(), self.log_window.entries_view.header())
        widths = [(header, [header.sectionSize(i) for i in range(header.count())]) for header in headers]

        def preview(scheme, size, percent):
            """Die Spalten wachsen mit, sonst wäre zum Beispiel der Zeitstempel abgeschnitten."""
            self._set_scheme(scheme)
            self._apply_view(size, percent)
            for header, sizes in widths:
                for column, width in enumerate(sizes):
                    if width:                   # 0 = ausgeblendet
                        header.resizeSection(column, round(width * size / old[1]))

        dialog = ViewDialog(self, *old, preview)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            preview(*old)
            return
        self._list_widths = {key: [round(width * theme.font_size() / old[1]) for width in sizes]
                             for key, sizes in self._list_widths.items()}

    def _header_widths(self):
        header = self.tree.header()
        return [header.sectionSize(column) for column in range(header.count())]

    def _switch_widths(self, key):
        """Merkt sich die Spaltenbreiten des bisherigen Typs und stellt die des neuen ein."""
        if key == self._widths_type:
            return
        self._list_widths[self._widths_type] = self._header_widths()
        self._widths_type = key
        self._use_widths()

    def _use_widths(self):
        header = self.tree.header()
        last = header.logicalIndex(header.count() - 1)      # füllt immer den Rest
        sizes = self._list_widths.get(self._widths_type, self._list_widths[BASE_WIDTHS])
        for column, width in enumerate(sizes):
            if column != last:
                header.resizeSection(column, width)

    # --- Einstellungen --------------------------------------------------------------

    def _layout_parts(self):
        return (("window", self.saveGeometry, self.restoreGeometry),
                ("split_main", self.main_split.saveState, self.main_split.restoreState),
                ("split_right", self.right_split.saveState, self.right_split.restoreState),
                ("columns_list", self.tree.header().saveState, self.tree.header().restoreState),
                ("columns_props", self.props.header().saveState, self.props.header().restoreState),
                ("columns_history", self.history_view.horizontalHeader().saveState,
                 self.history_view.horizontalHeader().restoreState),
                *self.script_window.layout_parts(), *self.log_window.layout_parts())

    def _restore(self):
        self.resize(*c.DEFAULT_SIZE)
        self.main_split.setSizes(c.DEFAULT_SPLIT_MAIN)
        self.right_split.setSizes(c.DEFAULT_SPLIT_RIGHT)
        for column, width in ((L_NAME, 230), (L_STATE, 90), (L_TIME, 140), (L_ID, 60), (L_TYPE, 80)):
            self.tree.setColumnWidth(column, width)
        for column, width in ((P_NAME, 210), (P_VALUE, 260)):
            self.props.setColumnWidth(column, width)
        for column, width in enumerate((140, 110, 90, 240, 60, 90)):
            self.history_view.setColumnWidth(column, width)
        self._apply_view(theme.font_size(),
                         self.settings.get_int("row_percent", c.ROW_PERCENTS[0], c.ROW_PERCENTS))
        for key, _, restore in self._layout_parts():
            state = self.settings.get(key)
            if state:
                restore(state)
        self.props.set_alphabetical(self.settings.get_bool("props_alphabetical", False))
        self.type_box.setCurrentIndex(max(0, self.type_box.findData(self.settings.get("type", ""))))
        self._list_widths = self.settings.load_list_widths(len(LIST_HEADERS))
        self._list_widths.setdefault(BASE_WIDTHS, self._header_widths())
        self._widths_type = self.type_box.currentData()
        self._use_widths()
        self.only_selection.setChecked(self.settings.get_bool("only_selection", False))
        self.tabs.setCurrentIndex(1 if self.settings.get_bool("tab_value", False) else 0)

    def _save(self):
        for key, save, _ in self._layout_parts():
            self.settings.set(key, save())
        self.settings.set("scheme", self.scheme)
        self.settings.set("props_alphabetical", self.props.alphabetical)
        self.settings.set("script_folder", self.script_window.folder)
        self.settings.set("font_size", theme.font_size())
        self.settings.set("row_percent", self.row_percent)
        self.settings.set("ccu", self.ccu_box.currentText())
        self.settings.set("type", self.type_box.currentData())
        self.settings.set("only_selection", self.only_selection.isChecked())
        self.settings.set("tab_value", self.tabs.currentIndex() == 1)
        self.settings.save_ccus(self.configs)
        self.settings.save_pins(self.pins)
        self.settings.save_list_widths({**self._list_widths, self._widths_type: self._header_widths()})
        self.settings.sync()

    # --- Verbindungen ---------------------------------------------------------------

    def _fill_ccus(self, name):
        self.ccu_box.clear()
        self.ccu_box.addItems([config.name for config in self.configs])
        self.ccu_box.setCurrentIndex(max(0, self.ccu_box.findText(name)))
        if self.configs:
            QTimer.singleShot(0, self._ccu_changed)
        else:
            self.connection_label.setText("Noch keine CCU eingetragen, siehe \"CCUs verwalten ...\"")

    def _manage_ccus(self):
        dialog = CcuListDialog(self, self.configs)
        accepted = dialog.exec() == dialog.DialogCode.Accepted
        used = {config.secret for config in (dialog.configs if accepted else self.configs)}
        for secret in dialog.secrets - used:
            passwords.forget(secret)
        if not accepted:
            return
        before = {config.name: config for config in self.configs}
        self.configs = dialog.configs
        for old, new in dialog.renamed.items():
            if old in self.pins:
                self.pins[new] = self.pins.pop(old)
            self.history_model.rename_ccu(old, new)
            self._store_history(lambda store: store.rename_ccu(old, new))
        self.passwords.update(dialog.passwords)
        after = {config.name: config for config in self.configs}
        for name in list(self.sessions):
            if after.get(name) != before.get(name) or name in dialog.passwords:
                self._drop_session(name)
        self._save()
        current = self.ccu_box.currentText()
        if after.get(current) != before.get(current):
            self.log_window.forget()    # gleicher Name, aber vielleicht eine andere CCU
        self._fill_ccus(current)

    def _drop_session(self, name):
        session = self.sessions.pop(name, None)
        self.systems.pop(name, None)
        if name == self.ccu_box.currentText():
            self._set_details_job(None)     # eine Antwort kommt nicht mehr
        self._show_system()
        if session:
            self.script_window.connection_lost(name)
            self.log_window.connection_lost(name)
            session.disconnect_all()
            session.close()
            self._show_state(self.live_label, "Live aus")

    def config(self):
        name = self.ccu_box.currentText()
        return next((config for config in self.configs if config.name == name), None)

    def session(self):
        """Sitzung der gewählten CCU, fragt bei Bedarf nach dem Kennwort."""
        config = self.config()
        if not config:
            return None
        if config.name in self.sessions:
            return self.sessions[config.name]
        password = self.passwords.get(config.name)
        if password is None and config.name not in self._rejected:
            password = passwords.load(config.secret)
        if password is None:
            password, ok = QInputDialog.getText(
                self, c.APP_TITLE, f"Kennwort für {config.user} auf {config.name}:",
                QLineEdit.EchoMode.Password)
            if not ok:
                return None
            if config.secret:
                passwords.forget(config.secret)
                try:
                    config.secret = passwords.store(password)
                except CcuError as err:
                    config.secret = ""
                    self.statusBar().showMessage(str(err), c.STATUS_MESSAGE_MS)
                self._save()
        self._rejected.discard(config.name)
        self.passwords[config.name] = password
        session = CcuSession(config, password)
        session.finished.connect(self._job_finished)
        session.history.connect(self._history)
        session.names.connect(self._names)
        session.status.connect(self._status)
        session.system.connect(self._system)
        session.live_status.connect(self._live_status)
        self.sessions[config.name] = session
        return session

    def _ccu_changed(self):
        self.script_window.set_ccu(self.ccu_box.currentText())
        self.log_window.set_ccu(self.ccu_box.currentText())
        self.back.clear()
        self.back_button.setEnabled(False)
        self._clear_details()
        self._show_system()
        self.reload()

    def _system(self, name, info):
        self.systems[name] = info
        self._show_system()

    def _show_system(self):
        """Angaben zur gewählten CCU, leer solange sie nicht verbunden ist."""
        info = self.systems.get(self.ccu_box.currentText())
        self.system_label.setText("" if not info else "     ".join(
            f"{label}: {info[key] or 'unbekannt'}" for label, key in
            (("System", "name"), ("Benutzer", "user"), ("Firmware", "firmware"), ("ReGaHss", "rega"))))

    def _status(self, name, text, failed):
        if name == self.ccu_box.currentText():
            self._show_state(self.connection_label, f"{name}: {text}", failed)

    def _live_status(self, name, text, failed):
        self._show_state(self.live_label, f"{name}: {text}", failed)

    def _show_state(self, label, text, failed=False):
        """Text in der Statuszeile, ohne Verbindung auf rotem Grund (theme.py)."""
        label.setText(text)
        label.setProperty("failed", failed)
        label.style().unpolish(label)
        label.style().polish(label)

    # --- Aufträge -------------------------------------------------------------------

    def _submit(self, slot, function, done, failed=None, always=False):
        """always: das Ergebnis auch melden, wenn inzwischen eine andere CCU gewählt ist."""
        session = self.session()
        if session:
            session.submit(slot, (session, done, failed, always), function)
        return session is not None

    def _job_finished(self, token, result, error):
        session, done, failed, always = token
        if self.sessions.get(session.config.name) is not session:
            return
        if error is None:
            if always or session is self.sessions.get(self.ccu_box.currentText()):
                done(result)
            return
        if failed:
            failed(error)
        self._show_error(session, error)

    def _show_error(self, session, error):
        config = session.config
        if isinstance(error, CertificateChanged):
            self._drop_session(config.name)
            warning = ("\n\nWenn du an der CCU nichts geändert hast, brich hier ab."
                       if error.known else "")
            answer = QMessageBox.question(
                self, c.APP_TITLE, f"{config.name}: {error}{warning}\n\nSHA-256-Fingerabdruck:\n"
                f"{error.fingerprint}\n\nDiesem Zertifikat vertrauen?")
            if answer == QMessageBox.StandardButton.Yes:
                config.fingerprint = error.fingerprint
                self._save()
                self.reload()
            return
        if isinstance(error, LoginFailed):
            self._drop_session(config.name)
            self.passwords.pop(config.name, None)
            self._rejected.add(config.name)     # beim nächsten Mal nachfragen
            QMessageBox.warning(self, c.APP_TITLE, f"{config.name}: {error}\n\n"
                                "Mit \"Aktualisieren\" kannst du dich neu anmelden.")
            return
        if isinstance(error, ConnectionFailed) and config.name == self.ccu_box.currentText():
            return                              # steht schon rot in der Statuszeile
        self.statusBar().showMessage(f"{config.name}: {error}", c.STATUS_MESSAGE_MS)

    # --- Skript testen ----------------------------------------------------------------

    def _show_script_window(self):
        self._to_front(self.script_window)

    def _show_log_window(self):
        was_open = self.log_window.isVisible()
        self._to_front(self.log_window)
        if not was_open:
            self.log_window.reload()

    @staticmethod
    def _to_front(window):
        window.show()
        window.raise_()
        window.activateWindow()

    def _run_script(self, script, done, failed):
        return self._submit(None, lambda rega: rega.test_script(script), done, failed, always=True)

    # --- Liste links ------------------------------------------------------------------

    def reload(self):
        key = self.type_box.currentData()
        shown = (self.ccu_box.currentText(), key)
        self._switch_widths(key)
        if shown != self._shown_list:
            self._shown_list = shown
            self._expanded_ids, self._current_id = set(), ""
            self.back.clear()
            self.back_button.setEnabled(False)
            self._clear_details()
            self._update_history_filter()
        elif self._items:               # neu lesen: aufgeklappte Zweige und Auswahl merken
            self._expanded_ids = {oid for oid, items in self._items.items()
                                  if any(item.isExpanded() for item in items)}
            current = self.tree.currentItem()
            self._current_id = current.data(0, ROLE_INFO).id if current else ""
        self._clear_list()
        if key == catalog.PINNED:
            pins = sorted(self.pins.get(self.ccu_box.currentText(), ()), key=int)

            def load(rega):
                infos = rega.describe(pins)
                return [i for i in pins if i in infos], {}, infos
        else:
            with_members = next(entry[2] for entry in catalog.CATEGORIES if entry[1] == key)

            def load(rega):
                return rega.list_category(key, with_members)
        self._submit("list", load, self._show_list)
        self._update_watch()

    def _refresh(self):
        self.reload()
        if self.current:
            self._load_details(self.current.id)

    def _show_list(self, result):
        ids, members, infos = result
        self._clear_list()
        items = []
        for oid in sorted(ids, key=lambda i: infos[i].name.lower()):
            item = self._list_item(infos[oid])
            for child in members.get(oid, ()):
                if child in infos:
                    item.addChild(self._list_item(infos[child]))
            if oid in members:
                item.setData(0, ROLE_LOADED, True)
                item.setChildIndicatorPolicy(
                    QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
            items.append(item)
        self.tree.addTopLevelItems(items)
        self._restore_branches()
        self.list_search.refresh()
        self._load_for_search(self.list_search.needle())

    def _clear_list(self):
        self._list_token = object()
        self._to_load = None
        self.list_search.forget()
        self.tree.clear()
        self._items.clear()

    def _restore_branches(self):
        """Nach dem Neulesen Zweige wieder aufklappen und die Zeile wieder auswählen."""
        for oid in self._expanded_ids & self._items.keys():
            for item in self._items[oid]:
                item.setExpanded(True)
        if self._current_id in self._items and not self.tree.currentItem():
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(self._items[self._current_id][0])
            self.tree.blockSignals(False)

    def _list_item(self, info):
        item = QTreeWidgetItem()
        item.setData(0, ROLE_INFO, info)
        set_cell(item, L_NAME, info.name or "(ohne Namen)")
        self._set_state(item, info.value, info.text, info.unit, info.time)
        item.setText(L_ID, info.id)
        item.setText(L_TYPE, info.kind or info.type)
        set_cell(item, L_INFO, info.info)
        set_hint(item, info.hint)
        item.setData(0, theme.INACTIVE, info.inactive)
        if info.type in catalog.BRANCH_TYPES:
            item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        self._mark_pinned(item, info.id)
        self._items.setdefault(info.id, []).append(item)
        return item

    @staticmethod
    def _set_state(item, value, text, unit, time):
        shown = with_unit(value, unit)
        set_cell(item, L_STATE, f"{shown} ({text})" if shown and text else shown or text)
        item.setText(L_TIME, "" if catalog.is_never(time) else time)

    def _expand(self, item):
        self._load_children([item])

    def _load_children(self, items, then=lambda items: None):
        """Lädt fehlende Unterobjekte nach und übergibt die neuen Zeilen an then()."""
        items = [item for item in items if not item.data(0, ROLE_LOADED)]
        generation = self._list_token
        for item in items:
            item.setData(0, ROLE_LOADED, True)
        parents = [(item.data(0, ROLE_INFO).id, item.data(0, ROLE_INFO).type) for item in items]

        def show(children):
            if generation is not self._list_token:
                return                  # Liste wurde inzwischen neu aufgebaut
            new = []
            for item, (oid, _) in zip(items, parents):
                added = [self._list_item(child) for child in children.get(oid, ())]
                item.addChildren(added)
                item.setChildIndicatorPolicy(
                    QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
                new += added
            self._restore_branches()
            self.list_search.refresh_later()
            then(new)

        def failed(_error):
            if generation is self._list_token:
                self._to_load = None
                for item in items:
                    item.setData(0, ROLE_LOADED, False)
                    item.setExpanded(False)

        if items:
            self._submit(None, lambda rega: rega.children(parents), show, failed)
        else:
            then([])

    # Datenpunkte und Programmteile lädt die Liste erst beim Aufklappen. Damit die
    # Suche sie findet, holt sie den Rest beim ersten Suchbegriff in kleinen Paketen,
    # dazwischen kommen andere Abfragen an die Reihe.

    def _load_for_search(self, needle):
        if needle and self._to_load is None:
            self._to_load = deque(item for items in self._items.values() for item in items
                                  if self._is_unloaded(item))
            self._load_next()

    @staticmethod
    def _is_unloaded(item):
        return item.data(0, ROLE_INFO).type in catalog.BRANCH_TYPES and not item.data(0, ROLE_LOADED)

    def _load_next(self):
        queue = self._to_load
        if not queue or not self.list_search.needle():
            self._to_load = None
            self.statusBar().clearMessage()
            return
        self.statusBar().showMessage(f"Suche lädt Unterobjekte, noch {len(queue)} Zweige ...")
        chunk = [queue.popleft() for _ in range(min(c.CHILDREN_CHUNK, len(queue)))]

        def then(new):
            if self._to_load is queue:
                queue.extend(item for item in new if self._is_unloaded(item) and not _repeats(item))
                self._load_next()

        self._load_children(chunk, then)

    def _list_actions(self, index):
        infos = [item.data(0, ROLE_INFO) for item in self.tree.selectedItems()]
        ids = {info.id for info in infos if info.type in catalog.LIVE_TYPES}
        if not ids:
            return []
        pinned = self.pins.get(self.ccu_box.currentText(), set())
        action = QAction("Nicht mehr beobachten" if ids <= pinned else "Beobachten", self)
        action.setToolTip("Beobachtete Objekte bleiben im Live-Betrieb abonniert")
        action.triggered.connect(lambda: self._set_pins(ids, not ids <= pinned))
        return [action]

    def _set_pins(self, ids, pin):
        pins = self.pins.setdefault(self.ccu_box.currentText(), set())
        pins.symmetric_difference_update(ids - pins if pin else ids & pins)
        for oid in ids:
            for item in self._items.get(oid, ()):
                self._mark_pinned(item, oid)
        self._update_watch()

    def _show_pinned(self):
        """Von der Historie aus zur Liste der beobachteten Objekte."""
        if not self.pins.get(self.ccu_box.currentText()):
            QMessageBox.information(
                self, c.APP_TITLE, "Auf dieser CCU wird noch nichts dauerhaft beobachtet.\n\nLinks mit der "
                "rechten Maustaste auf einen Datenpunkt oder eine Systemvariable klicken und "
                "\"Beobachten\" wählen.")
            return
        self.type_box.setCurrentIndex(self.type_box.findData(catalog.PINNED))
        self.reload()

    def _mark_pinned(self, item, oid):
        font = item.font(L_NAME)
        font.setBold(oid in self.pins.get(self.ccu_box.currentText(), ()))
        item.setFont(L_NAME, font)

    # --- Eigenschaften rechts -----------------------------------------------------------

    def _selection_changed(self):
        item = self.tree.currentItem()
        if item:
            self.back.clear()
            self.back_button.setEnabled(False)
            self._load_details(item.data(0, ROLE_INFO).id)

    def _load_details(self, oid, show_wait=True):
        job = object()

        def done(details):
            if job is self._details_job:        # sonst wurde inzwischen geleert oder anderes gewählt
                self._set_details_job(None)
                self._show_details(details)

        def failed(_error):
            if job is self._details_job:
                self._set_details_job(None)

        if self._submit("details", lambda rega: rega.details(oid, True), done, failed):
            self._set_details_job(job, show_wait)

    def _set_details_job(self, job, show_wait=True):
        """Solange gewählte Eigenschaften geladen werden, zeigt der Mauszeiger den Wartekringel."""
        self._details_job = job
        if job and show_wait:
            self.main_split.setCursor(Qt.CursorShape.WaitCursor)
        else:
            self.main_split.unsetCursor()

    def _clear_details(self):
        self._set_details_job(None)
        self.current = None
        self.selection_ids = []
        self._live_props.clear()
        self.prop_search.forget()
        self.props.clear()
        self._show_title(None)
        self.value_view.clear()

    def _show_details(self, details):
        same = self.current and self.current.id == details.info.id
        if same and self._update_in_place(details):
            return
        closed = {item.text(P_NAME) for item in self._prop_roots() if not item.isExpanded()} if same else set()
        opened = {item.text(P_NAME) for item in self._prop_roots() if item.isExpanded()} if same else set()
        scroll = self.props.verticalScrollBar().value() if same else 0
        self._clear_details()
        self.current = details.info
        self.selection_ids = details.live_ids
        self._show_title(details.info)
        for prop in details.properties:
            item = self._prop_item(prop, self.props.topLevelItemCount())
            self.props.addTopLevelItem(item)
            name = item.text(P_NAME)
            item.setExpanded(name in opened or (prop.name == "Datenpunkte" and name not in closed))
        self.props.sort_rows()
        self.props.verticalScrollBar().setValue(scroll)
        self._mark_writable()
        self.prop_search.refresh()
        self._update_watch()
        self._update_history_filter()

    def _show_title(self, info):
        text = _title(info) if info else ""
        self.title.setText(text)
        self.title.setToolTip(f"<qt>{html.escape(text)}</qt>" if text else "")    # Namen können HTML enthalten

    def _update_in_place(self, details):
        """Gleicher Aufbau: nur Texte tauschen, Markierung und Bildlauf bleiben."""
        def same_shape(items, properties):
            return len(items) == len(properties) and all(
                (item.data(0, ROLE_PROP).name, [ref.id for ref in item.data(0, ROLE_PROP).refs])
                == (prop.name, [ref.id for ref in prop.refs])
                and (not prop.children or same_shape(_children(item), prop.children))
                and len(item.data(0, ROLE_PROP).children) == len(prop.children)
                for item, prop in zip(items, properties))

        def update(items, properties):
            for item, prop in zip(items, properties):
                item.setData(0, ROLE_PROP, prop)
                set_cell(item, P_VALUE, prop.value)
                set_cell(item, P_TEXT, prop.text)
                set_hint(item, prop.hint)
                if prop.children:
                    update(_children(item), prop.children)

        if not same_shape(self._prop_roots(), details.properties):
            return False
        self.current = details.info
        self._show_title(details.info)
        update(self._prop_roots(), details.properties)
        self._show_full_value()
        self.prop_search.refresh_later()
        return True

    def _prop_roots(self):
        """Oberste Zeilen in der festen Reihenfolge, egal wie gerade sortiert ist."""
        return sorted((self.props.topLevelItem(i) for i in range(self.props.topLevelItemCount())),
                      key=lambda item: item.order)

    def _prop_item(self, prop, order):
        name = catalog.DISPLAY_NAMES.get(prop.name, prop.name)
        item = PropertyItem((name,), name, order, group=prop.group)
        item.setData(0, ROLE_PROP, prop)
        set_cell(item, P_VALUE, prop.value)
        set_cell(item, P_TEXT, prop.text)
        set_hint(item, prop.hint)
        if prop.live_id:
            self._live_props.setdefault(prop.live_id, []).append(item)
        for child in prop.children:
            item.addChild(self._prop_item(child, item.childCount()))
        if len(prop.refs) > 1:
            for ref in prop.refs:
                child = PropertyItem((ref.type, ref.id, ref.name), order=item.childCount())
                child.setData(0, ROLE_PROP, _reference(ref))
                item.addChild(child)
        return item

    def _writable(self, prop):
        if not self.current or not prop or prop.children or prop.refs:
            return False
        return prop.name in catalog.WRITABLE.get(self.current.type, ())

    def _mark_writable(self):
        allowed = self.write_box.isChecked()
        for item in self._prop_roots():
            prop = item.data(0, ROLE_PROP)
            name = catalog.DISPLAY_NAMES.get(prop.name, prop.name)
            item.setText(P_NAME, f"{name} *" if allowed and self._writable(prop) else name)

    def _prop_actions(self, index):
        prop = self.props.itemFromIndex(index).data(0, ROLE_PROP)
        actions = []
        if prop and len(prop.refs) == 1:
            action = QAction(f"Öffnen: {prop.refs[0].name}", self)
            action.triggered.connect(lambda: self._jump(prop.refs[0].id))
            actions.append(action)
        if self.write_box.isChecked() and self._writable(prop):
            action = QAction("Wert schreiben ...", self)
            action.triggered.connect(lambda: self._write(prop))
            actions.append(action)
        return actions

    def _prop_activated(self, item, _column):
        prop = item.data(0, ROLE_PROP)
        if prop and len(prop.refs) == 1:
            self._jump(prop.refs[0].id)
        elif self.write_box.isChecked() and self._writable(prop):
            self._write(prop)
        elif item.childCount():
            item.setExpanded(not item.isExpanded())

    def _show_full_value(self):
        item = self.props.currentItem()
        self.value_view.setPlainText(full_text(item, P_VALUE) if item else "")

    def _jump(self, oid):
        if self.current:
            self.back.append(self.current.id)
            self.back_button.setEnabled(True)
        self._load_details(oid)

    def _go_back(self):
        if self.back:
            self._load_details(self.back.pop())
        self.back_button.setEnabled(bool(self.back))

    def _open_id(self):
        text, ok = QInputDialog.getText(self, c.APP_TITLE, "Objekt-ID:")
        if ok and text.strip():
            if text.strip().isdigit():
                self._jump(text.strip())
            else:
                self.statusBar().showMessage("Eine ID besteht nur aus Ziffern.", c.STATUS_MESSAGE_MS)

    # --- Schreiben ------------------------------------------------------------------------

    def _write(self, prop):
        info = self.current
        values = {item.data(0, ROLE_PROP).name: full_text(item, P_VALUE) for item in self._prop_roots()}
        value = values.get(prop.name, "")
        if prop.name == "Value" and not int(values.get("Operations") or 0) & catalog.OPERATION_WRITE:
            QMessageBox.information(self, c.APP_TITLE, "Dieser Datenpunkt ist nicht schreibbar.")
            return
        kind = catalog.WRITABLE[info.type][prop.name]
        value_type = values.get("ValueType")
        entries = values.get("ValueList", "").split(";")
        choices = []
        if kind == "bool" or (kind == "value" and value_type == catalog.IVT_BINARY):
            choices = [(key, value_text(key, values.get("ValueName0", ""), values.get("ValueName1", ""), "")
                        if prop.name == "Value" else "") for key in ("false", "true")]
        elif prop.name == "Value" and value_type == catalog.IVT_INTEGER and entries != [""]:
            choices = [(str(i), entry) for i, entry in enumerate(entries)]
        multiline = (not choices and prop.name in catalog.MULTILINE
                     and value_type not in (catalog.IVT_FLOAT, catalog.IVT_INTEGER))
        title = f"{info.name}  ({info.type}, ID {info.id}) auf {self.ccu_box.currentText()}"
        if info.type == "HSSDP" and prop.name == "Value":
            title += "\nDer Wert wird sofort an das Gerät gesendet."
        dialog = WriteDialog(self, title, prop.name, value, choices, multiline)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        text = dialog.text()

        def write(rega):
            rega.write(info.id, info.type, prop.name, text)
            return rega.details(info.id, True)

        def done(details):
            self.statusBar().showMessage(f"{prop.name} geschrieben", c.STATUS_MESSAGE_MS)
            if self.current and self.current.id == info.id:
                self._show_details(details)
            self._update_list_item(details.info)

        self._submit(None, write, done)

    def _update_list_item(self, info):
        for item in self._items.get(info.id, ()):
            item.setData(0, ROLE_INFO, info)
            set_cell(item, L_NAME, info.name or "(ohne Namen)")
            self._set_state(item, info.value, info.text, info.unit, info.time)
            set_cell(item, L_INFO, info.info)
            set_hint(item, info.hint)
            item.setData(0, theme.INACTIVE, info.inactive)

    # --- Live -------------------------------------------------------------------------------

    def _live_toggled(self):
        self._update_watch()

    def _update_watch(self):
        """Jede verbundene CCU beobachtet ihre Merkliste, die gewählte auch die Auswahl."""
        live = self.live_box.isChecked()
        selected = self.ccu_box.currentText()
        for name, session in self.sessions.items():
            ids = set(self.pins.get(name, ())) | (set(self.selection_ids) if name == selected else set())
            session.watch(ids if live else ())
        self._show_recording(live)

    def _show_recording(self, live):
        """Sagt über der Historie, was gerade aufgezeichnet wird."""
        pinned = sum(len(self.pins.get(name, ())) for name in self.sessions)
        if not live:
            text = "Aufzeichnung aus. Oben \"Live mit Historie\" einschalten."
        elif not self.selection_ids and not pinned:
            text = "Aufzeichnung an, links einen Datenpunkt, ein Gerät oder eine Systemvariable wählen."
        else:
            text = f"Aufzeichnung läuft: Auswahl {len(self.selection_ids)}, beobachtet {pinned}"
        self.record_label.setText(text)

    def _names(self, ccu, infos):
        for oid, info in infos.items():
            self.names[ccu, oid] = info

    def _history(self, ccu, entries):
        rows = []
        for kind, change in entries:
            info = self.names.get((ccu, change.id))
            text = info.text_for(change.value) if info else ""
            rows.append((change.time, change.value, text, info.name if info else "", change.id, ccu, kind))
        bar = self.history_view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum()
        self._add_history(rows)
        if at_end:
            self.history_view.scrollToBottom()
        if ccu == self.ccu_box.currentText():
            for kind, change in entries:
                if kind != NOTE:
                    self._show_change(ccu, change)

    # --- Gespeicherte Historie ----------------------------------------------------------------

    def _open_history(self):
        self.store = None
        self._after_restart = False     # vor dem ersten neuen Eintrag die Pause vermerken
        self._prune_timer = QTimer(self, interval=c.HISTORY_PRUNE_MS)
        self._prune_timer.timeout.connect(lambda: self._store_history(HistoryStore.prune))
        try:
            self.store = HistoryStore(history_path())
            self.store.prune()
            rows = self.store.load(c.HISTORY_MAX_ROWS)
        except (sqlite3.Error, OSError) as err:
            self._history_failed(err)
            return
        if rows:
            self.history_model.append(rows)
            self._after_restart = True
            QTimer.singleShot(0, self.history_view.scrollToBottom)
        self._prune_timer.start()

    def _add_history(self, rows):
        if self._after_restart:
            self._after_restart = False
            rows = [(now_text(), "Programm neu gestartet, dazwischen wurde nicht aufgezeichnet",
                     "", "", "", "", NOTE)] + rows
        self.history_model.append(rows)
        self._store_history(lambda store: store.append(rows))

    def _store_history(self, action):
        """Ein Fehler beim Speichern darf die Anzeige nicht aufhalten."""
        if not self.store:
            return
        try:
            action(self.store)
        except sqlite3.OperationalError as err:
            self.statusBar().showMessage(f"Historie nicht gespeichert: {err}", c.STATUS_MESSAGE_MS)
        except sqlite3.Error as err:
            self._history_failed(err)

    def _history_failed(self, err):
        self.store = None
        QMessageBox.warning(self, c.APP_TITLE, "Die Historie wird nicht mehr gespeichert, die Anzeige "
                            f"läuft weiter.\n\n{history_path()}\n{err}")

    def _clear_history(self):
        box = QMessageBox(QMessageBox.Icon.Question, c.APP_TITLE,
                          "Was soll geleert werden?\n\nNur die Anzeige: Nach dem nächsten Start sind die "
                          "Einträge wieder da.\nAuch die Datei: Die gespeicherte Historie aller CCUs "
                          "wird endgültig gelöscht.", parent=self)
        only_view = box.addButton("Nur die Anzeige", QMessageBox.ButtonRole.AcceptRole)
        everything = box.addButton("Auch die Datei", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(only_view)
        box.setEscapeButton(box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole))
        everything.setEnabled(self.store is not None)
        box.exec()
        if box.clickedButton() is everything:
            self._store_history(HistoryStore.clear)
            self._after_restart = False
        elif box.clickedButton() is not only_view:
            return
        self.history_model.clear()

    def _show_change(self, ccu, change):
        info = self.names.get((ccu, change.id))
        text, unit = (info.text_for(change.value), info.unit) if info else ("", "")
        for item in self._items.get(change.id, ()):
            self._set_state(item, change.value, text, unit, change.time)
        for item in self._live_props.get(change.id, ()):
            if item.parent():           # Datenpunkt in der Gruppe eines Geräts oder Kanals
                set_cell(item, P_VALUE, with_unit(change.value, unit))
                set_cell(item, P_TEXT, time_and_text(change.time, text))
            else:
                self._show_own_change(change, text)
        self._show_full_value()

    def _show_own_change(self, change, text):
        """Das Objekt selbst ist gewählt: Wert, Klartext und Zeitstempel nachführen."""
        for item in self._prop_roots():
            name = item.data(0, ROLE_PROP).name
            if name == "Value":
                set_cell(item, P_VALUE, change.value)
                set_cell(item, P_TEXT, text)
            elif name == "ValueName":
                set_cell(item, P_VALUE, text)
            elif name == "Timestamp":
                set_cell(item, P_VALUE, change.time)
                set_cell(item, P_TEXT, catalog.explain(name, change.time))
        # LastValue, LastTimestamp usw. ändern sich mit, die liest nur eine Abfrage
        if not self._reread_timer.isActive():
            self._reread_timer.start()

    def _reread(self):
        if self._details_job:
            # Würde die laufende Abfrage verdrängen. Die kann aber älter sein als die
            # Meldung, deshalb danach trotzdem neu lesen.
            self._reread_timer.start()
        elif self.current:
            self._load_details(self.current.id, show_wait=False)

    def _update_history_filter(self):
        only = self.only_selection.isChecked()
        self.history_filter.restrict(self.ccu_box.currentText(),
                                     set(self.selection_ids) if only else None)
        self.history_view.scrollToBottom()

    # --- Ende ---------------------------------------------------------------------------------

    def closeEvent(self, event):
        self._save()
        self.script_window.close()
        self.log_window.close()
        self.hide()
        QApplication.processEvents()
        sessions = list(self.sessions.values())
        for session in sessions:
            session.disconnect_all()
            session.close()
        # Fenster ist schon weg. Der laufende Poll endet nach höchstens 10 s, erst
        # dann lässt sich der Abo-Client sauber abmelden.
        for session in sessions:
            session.join(c.SHUTDOWN_WAIT_S)
        if self.store:
            self.store.close()
        event.accept()


def _title(info):
    return f"{info.name or '(ohne Namen)'}   ({info.type}, ID {info.id})"


def _children(item):
    return [item.child(i) for i in range(item.childCount())]


def _repeats(item):
    """Steckt das Objekt schon weiter oben im selben Zweig? Sonst liefe das Nachladen im Kreis."""
    oid, parent = item.data(0, ROLE_INFO).id, item.parent()
    while parent:
        if parent.data(0, ROLE_INFO).id == oid:
            return True
        parent = parent.parent()
    return False


def _reference(info):
    """Zeile für ein Objekt aus einer ID-Liste."""
    return Property(info.type, info.id, info.name, refs=[info])
