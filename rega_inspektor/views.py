"""Tabellen und Bäume, aus denen sich alles kopieren lässt."""

from collections import deque

from PyQt6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import QAbstractItemView, QApplication, QMenu, QTableView, QTreeWidget, QTreeWidgetItem

from . import constants as c, theme

FULL_TEXT = Qt.ItemDataRole.UserRole + 50   # ungekürzter Text einer Zelle


def _cell(index):
    full = index.data(FULL_TEXT)
    text = full if full is not None else index.data()
    return "" if text is None else str(text)


def _flat(text):
    """Zeilenumbrüche würden die Zeilen einer kopierten Tabelle zerreißen."""
    return text.replace("\r", "").replace("\n", "\\n").replace("\t", "\\t")


class CopyMixin:
    """Strg+C kopiert die markierten Zellen, das Kontextmenü auch Zeilen und alles."""

    def init_copy(self):
        action = QAction("Kopieren", self)
        action.setShortcut(QKeySequence.StandardKey.Copy)
        action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        action.triggered.connect(self.copy_selection)
        self.addAction(action)
        self._copy_action = action
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)
        self.extra_actions = lambda index: []
        self.whole_rows = self.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
        self.row_delegate = theme.RowDelegate(self)
        self.setItemDelegate(self.row_delegate)
        self.setMouseTracking(True)

    def mouseMoveEvent(self, event):
        self.row_delegate.set_hover(self.indexAt(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.row_delegate.set_hover(QModelIndex())
        super().leaveEvent(event)

    def selectionChanged(self, selected, deselected):
        super().selectionChanged(selected, deselected)
        self.viewport().update()            # die übrigen Zellen der Zeile färben sich mit

    def _visible_columns(self):
        header = self.header() if isinstance(self, QTreeWidget) else self.horizontalHeader()
        columns = [header.logicalIndex(i) for i in range(header.count())]
        return [column for column in columns if not header.isSectionHidden(column)]

    def _all_rows(self, parent=QModelIndex()):
        """Alle Zeilen in Anzeigereihenfolge, bei Bäumen auch eingeklappte."""
        model = self.model()
        for row in range(model.rowCount(parent)):
            index = model.index(row, 0, parent)
            if isinstance(self, QTreeWidget) and self.isRowHidden(row, parent):
                continue
            yield index
            yield from self._all_rows(index)

    def _row_text(self, index, columns):
        return "\t".join(_flat(_cell(index.siblingAtColumn(column))) for column in columns)

    def copy_selection(self):
        selected = self.selectedIndexes()
        if len(selected) == 1:
            QApplication.clipboard().setText(_cell(selected[0]))
            return
        rows = {}
        for index in selected:
            rows.setdefault(index.siblingAtColumn(0), set()).add(index.column())
        order = self._visible_columns()
        QApplication.clipboard().setText("\n".join(
            self._row_text(index, [column for column in order if column in rows[index]])
            for index in self._all_rows() if index in rows))

    def copy_cell(self, index):
        QApplication.clipboard().setText(_cell(index))

    def copy_rows(self):
        rows = {index.siblingAtColumn(0) for index in self.selectedIndexes()}
        columns = self._visible_columns()
        QApplication.clipboard().setText("\n".join(
            self._row_text(index, columns) for index in self._all_rows() if index in rows))

    def copy_all(self):
        columns = self._visible_columns()
        model = self.model()
        head = "\t".join(str(model.headerData(column, Qt.Orientation.Horizontal)) for column in columns)
        QApplication.clipboard().setText("\n".join(
            [head] + [self._row_text(index, columns) for index in self._all_rows()]))

    def _show_menu(self, position):
        menu = QMenu(self)
        index = self.indexAt(position)
        if index.isValid():
            for action in self.extra_actions(index):
                menu.addAction(action)
            if not menu.isEmpty():
                menu.addSeparator()
            menu.addAction("Zelle kopieren", lambda: self.copy_cell(index))
            menu.addAction("Zeilen kopieren", self.copy_rows)
        menu.addAction("Alles kopieren", self.copy_all)
        menu.exec(self.viewport().mapToGlobal(position))


class CopyTree(CopyMixin, QTreeWidget):
    def __init__(self, headers, select_rows):
        super().__init__()
        self.setHeaderLabels(headers)
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows if select_rows
                                  else QAbstractItemView.SelectionBehavior.SelectItems)
        self.header().setStretchLastSection(True)
        self.init_copy()

    def set_row_percent(self, percent):
        self.row_delegate.row_percent = percent
        self.scheduleDelayedItemsLayout()

    def drawBranches(self, painter, rect, index):
        color = self.row_delegate.row_color(index)
        if color:
            painter.fillRect(rect, color)
        super().drawBranches(painter, rect, index)


class PropertyItem(QTreeWidgetItem):
    """Zeile in PropertyTree. order: Platz in der festen Reihenfolge, group: Gruppe mit Unterzeilen."""

    def __init__(self, texts=(), name="", order=0, group=False):
        super().__init__(list(texts))
        self.name = name.lower()
        self.order = order
        self.group = group

    def __lt__(self, other):
        # Gruppen behalten ihren Platz über oder unter den Eigenschaften
        if self.parent() or self.group or other.group or not self.treeWidget().alphabetical:
            return self.order < other.order
        return self.name < other.name


class PropertyTree(CopyTree):
    """Ein Klick auf die erste Überschrift schaltet die alphabetische Sortierung an und aus."""

    def __init__(self, headers):
        super().__init__(headers, select_rows=False)
        self.headerItem().setToolTip(0, "Klick: alphabetisch sortieren, nochmal: wieder nach Bedeutung")
        self.header().sectionClicked.connect(
            lambda column: self.set_alphabetical(self.alphabetical != (column == 0)))
        self.set_alphabetical(False)

    def set_alphabetical(self, on):
        self.alphabetical = on
        header = self.header()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(on)
        if on:      # Qt hat den Pfeil beim Klick schon umgesetzt
            header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        self.sort_rows()

    def sort_rows(self):
        self.model().sort(0, Qt.SortOrder.AscendingOrder)


class CopyTable(CopyMixin, QTableView):
    def __init__(self):
        super().__init__()
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.horizontalHeader().setStretchLastSection(True)
        self.init_copy()
        self.set_row_percent(c.ROW_PERCENTS[0])

    def set_row_percent(self, percent):
        self.ensurePolished()               # erst dann gilt die Schrift aus dem Stylesheet
        height = self.fontMetrics().height() + c.TABLE_ROW_PADDING
        self.verticalHeader().setDefaultSectionSize(height * percent // 100)


def set_cell(item, column, text):
    """Lange und mehrzeilige Texte gekürzt zeigen, kopiert wird immer alles."""
    text = "" if text is None else str(text)
    short = _flat(text)
    if len(short) > c.CELL_PREVIEW_CHARS:
        short = short[:c.CELL_PREVIEW_CHARS] + " ..."
    item.setText(column, short)
    item.setData(column, FULL_TEXT, text if short != text else None)


def set_hint(item, text):
    """Tooltip über die ganze Zeile."""
    for column in range(c.MAX_COLUMNS):
        item.setToolTip(column, text)


def full_text(item, column):
    text = item.data(column, FULL_TEXT)
    return item.text(column) if text is None else text


class HistoryModel(QAbstractTableModel):
    """Angezeigte Historie, bei zu vielen Einträgen fallen die ältesten heraus."""

    HEADERS = ("Zeitstempel", "Wert", "Klartext", "Name", "ID", "CCU", "Art")
    COL_VALUE, COL_ID, COL_CCU = 1, 4, 5

    def __init__(self):
        super().__init__()
        self.rows = deque()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        text = self.rows[index.row()][index.column()]
        if role == FULL_TEXT:
            return text
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return _flat(text)[:c.CELL_PREVIEW_CHARS]
        return None

    def append(self, rows):
        rows = rows[-c.HISTORY_MAX_ROWS:]
        too_many = len(self.rows) + len(rows) - c.HISTORY_MAX_ROWS
        if too_many > 0:
            self.beginRemoveRows(QModelIndex(), 0, too_many - 1)
            for _ in range(too_many):
                self.rows.popleft()
            self.endRemoveRows()
        first = len(self.rows)
        self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
        self.rows.extend(rows)
        self.endInsertRows()

    def rename_ccu(self, old, new):
        self.beginResetModel()
        self.rows = deque(row[:self.COL_CCU] + (new,) + row[self.COL_CCU + 1:]
                          if row[self.COL_CCU] == old else row for row in self.rows)
        self.endResetModel()

    def clear(self):
        self.beginResetModel()
        self.rows.clear()
        self.endResetModel()


class HistoryFilter(QSortFilterProxyModel):
    """Zeigt auf Wunsch nur die Objekte der aktuellen Auswahl."""

    def __init__(self, model):
        super().__init__()
        self.setSourceModel(model)
        self._ccu, self._ids = "", None

    def restrict(self, ccu, ids):
        """ids=None zeigt alles."""
        self.beginResetModel()
        self._ccu, self._ids = ccu, ids
        self.endResetModel()

    def filterAcceptsRow(self, row, parent):
        if self._ids is None:
            return True
        entry = self.sourceModel().rows[row]
        oid, ccu = entry[HistoryModel.COL_ID], entry[HistoryModel.COL_CCU]
        if not oid:                         # Hinweis, ohne CCU gilt er für alle
            return ccu in ("", self._ccu)
        return ccu == self._ccu and oid in self._ids
