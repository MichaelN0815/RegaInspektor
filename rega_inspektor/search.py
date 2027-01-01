"""Suchen und Filtern in einem Baum."""

from PyQt6.QtCore import QEvent, QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QToolButton, QTreeWidgetItemIterator, QWidget)

from . import constants as c, theme
from .views import full_text

_FUNNEL = ((4, 8), (60, 8), (38, 34), (38, 58), (26, 50), (26, 34))     # in einem Feld von 64 x 64
_NEXT, _PREVIOUS, _STAY = 1, -1, 0


def _funnel_icon(palette):
    """Trichter: leer = aus, gefüllt = Filter aktiv."""
    icon = QIcon()
    shape = QPolygonF([QPointF(x, y) for x, y in _FUNNEL])
    for state in (QIcon.State.Off, QIcon.State.On):
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = (QColor(theme.colors(palette)["accent"]) if state == QIcon.State.On
                 else palette.buttonText().color())
        painter.setPen(QPen(color, 5))
        if state == QIcon.State.On:
            painter.setBrush(color)
        painter.drawPolygon(shape)
        painter.end()
        icon.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return icon


class TreeSearch(QWidget):
    """Leiste mit Filterschalter, Eingabefeld und zwei Pfeilen für einen Baum."""

    text_changed = pyqtSignal(str)

    def __init__(self, tree, columns, placeholder):
        super().__init__()
        self._tree = tree
        self._columns = columns
        self._opened = []           # nur für den Filter aufgeklappte Zweige
        self._hits = self._position = 0
        self._pending = False       # Treffer steht noch aus, Zweige werden noch geladen
        self.filter_button = QToolButton()
        self.filter_button.setCheckable(True)
        self.filter_button.setIcon(_funnel_icon(self.palette()))
        self.filter_button.setToolTip("Nur passende Einträge anzeigen")
        self.filter_button.toggled.connect(self._filter_toggled)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setToolTip(f"Mehrere Begriffe mit {c.SEARCH_OR} trennen, einer davon muss vorkommen")
        self.edit.setClearButtonEnabled(True)
        self.edit.installEventFilter(self)
        self._timer = QTimer(self, singleShot=True, interval=c.SEARCH_DELAY_MS)
        self._timer.timeout.connect(self._text_settled)
        self.edit.textChanged.connect(lambda: self._timer.start())
        self._refresh_timer = QTimer(self, singleShot=True, interval=c.SEARCH_DELAY_MS)
        self._refresh_timer.timeout.connect(self.refresh)
        self._count = QLabel()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.filter_button)
        row.addWidget(self.edit, 1)
        row.addWidget(self._count)
        for arrow, direction, tip in (
                (Qt.ArrowType.UpArrow, _PREVIOUS, "Vorheriger Treffer (Pfeil hoch)"),
                (Qt.ArrowType.DownArrow, _NEXT, "Nächster Treffer (Pfeil runter oder Enter)")):
            button = QToolButton()
            button.setArrowType(arrow)
            button.setToolTip(tip)
            button.clicked.connect(lambda _, step=direction: self.step(step))
            row.addWidget(button)

    # --- Zustand ------------------------------------------------------------------

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "filter_button"):
            self.filter_button.setIcon(_funnel_icon(self.palette()))

    def needle(self):
        return c.SEARCH_OR.join(self._terms())

    def _terms(self):
        """Suchbegriffe ohne leere, damit "temp|" beim Tippen nicht alles trifft."""
        return [term for part in self.edit.text().lower().split(c.SEARCH_OR) if (term := part.strip())]

    def filtering(self):
        return self.filter_button.isChecked() and bool(self.needle())

    def forget(self):
        """Vor dem Leeren des Baums aufrufen, die Zeilen gibt es danach nicht mehr."""
        self._opened.clear()

    # --- Bedienung ------------------------------------------------------------------

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            direction = {Qt.Key.Key_Down: _NEXT, Qt.Key.Key_Up: _PREVIOUS, Qt.Key.Key_Return: _NEXT,
                         Qt.Key.Key_Enter: _NEXT}.get(event.key())
            if direction is not None:
                self.step(direction)
                return True
        return super().eventFilter(watched, event)

    def _text_settled(self):
        self.text_changed.emit(self.needle())
        self.refresh()
        self._pending = not self.filtering() and bool(self.needle()) and not self.step(_STAY)
        if not self.filtering():
            self._show_current()

    def _filter_toggled(self):
        self.refresh()
        self._show_current()

    def step(self, direction):
        """Markiert den nächsten Treffer, am Ende geht es vorne weiter."""
        self._pending = False
        items = self._all_items()
        hits = [index for index, item in enumerate(items) if self._hit_column(item) is not None]
        if not hits:
            self._show_count(0, 0)
            return False
        current = self._tree.currentItem()
        position = next((i for i, item in enumerate(items) if item is current), -1)
        if direction == _PREVIOUS:
            target = next((i for i in reversed(hits) if i < position), hits[-1])
        else:
            first = position if direction == _STAY else position + 1
            target = next((i for i in hits if i >= first), hits[0])
        item = items[target]
        if item is not current:
            self._open_parents(item)
            self._tree.setCurrentItem(item, self._hit_column(item))
        self._tree.scrollToItem(item, QAbstractItemView.ScrollHint.EnsureVisible)
        self._show_count(hits.index(target) + 1, len(hits))
        return True

    # --- Baum -----------------------------------------------------------------------

    def refresh_later(self):
        """Nach neuen Zeilen, mehrfache Aufrufe werden zusammengefasst."""
        if self.needle() and not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def refresh(self):
        """Wendet den Filter neu an und zählt die Treffer."""
        filtering = self.filtering()
        self._tree.setUpdatesEnabled(False)
        try:
            self._hits, self._position = 0, 0
            for index in range(self._tree.topLevelItemCount()):
                self._visit(self._tree.topLevelItem(index), False, filtering, self._tree.currentItem())
            if not filtering:
                self._close_opened()
        finally:
            self._tree.setUpdatesEnabled(True)
        self._show_count(self._position, self._hits)
        if self._pending:
            self._pending = not self.step(_STAY)

    def _visit(self, item, parent_hit, filtering, current):
        """Setzt die Sichtbarkeit des Zweigs und zählt mit. Liefert, ob er Treffer enthält."""
        own = self._hit_column(item) is not None
        if own:
            self._hits += 1
            if item is current:
                self._position = self._hits
        # Liste statt any() mit Generator: jeder Unterzweig muss besucht werden
        below = any([self._visit(item.child(i), parent_hit or own, filtering, current)
                     for i in range(item.childCount())])
        hidden = filtering and not (own or parent_hit or below)
        if item.isHidden() != hidden:
            item.setHidden(hidden)
        if filtering and below and not item.isExpanded():
            item.setExpanded(True)
            self._opened.append(item)
        return below or own

    def _hit_column(self, item):
        terms = self._terms()
        if not terms:
            return None
        return next((column for column in self._columns
                     if any(term in full_text(item, column).lower() for term in terms)), None)

    def _all_items(self):
        iterator = QTreeWidgetItemIterator(self._tree)
        items = []
        while iterator.value():
            items.append(iterator.value())
            iterator += 1
        return items

    def _close_opened(self):
        """Klappt zu, was der Filter geöffnet hat, außer über der markierten Zeile."""
        keep = []
        item = self._tree.currentItem()
        while item:
            item = item.parent()
            keep.append(item)
        for item in self._opened:
            if not any(item is entry for entry in keep):
                item.setExpanded(False)
        self._opened.clear()

    @staticmethod
    def _open_parents(item):
        while item := item.parent():
            item.setExpanded(True)

    def _show_current(self):
        """Die markierte Zeile bleibt im Blick, auch wenn der Filter wegfällt."""
        item = self._tree.currentItem()
        if item and not item.isHidden():
            self._open_parents(item)
            self._tree.scrollToItem(item, QAbstractItemView.ScrollHint.PositionAtCenter)

    def _show_count(self, position, count):
        if not self.needle():
            self._count.clear()
        else:
            self._count.setText(f"{position} / {count}" if position else f"{count} Treffer")
