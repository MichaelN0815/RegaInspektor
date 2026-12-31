"""Aussehen: Symbol, Kopfzeile, Knöpfe, Farben für Auswahl und Mauszeiger, deutsche Texte von Qt."""

from pathlib import Path

from PyQt6.QtCore import QLibraryInfo, QPersistentModelIndex, Qt, QTranslator
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QWidget

from . import constants as c


# ">" statt Leerzeichen, sonst gilt die Schriftfarbe auch für die Tooltips der Kopfzeile.
# combobox-popup: Fusion legt sonst den gewählten Eintrag über das Feld, die Liste geht dann nach oben auf.
_STYLE = """
QPushButton, QToolButton {{ background: {button}; border: 1px solid {button_border}; border-radius: 3px; }}
QPushButton {{ padding: 4px 10px; }}
QToolButton {{ padding: 3px; }}
QPushButton:hover, QToolButton:hover {{ background: {button_hover}; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{ background: {button_down}; }}
QPushButton:disabled {{ background: {button_off}; }}
QComboBox {{ combobox-popup: 0; }}
#header {{ background: {header}; }}
#header > QLabel, #header > QCheckBox {{ color: {header_text}; }}
"""


def header():
    """Leere Kopfzeile in der Akzentfarbe."""
    widget = QWidget()
    widget.setObjectName("header")
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    return widget


def is_dark(palette):
    return palette.window().color().lightness() < c.DARK_LIGHTNESS


def colors(palette):
    return c.COLORS_DARK if is_dark(palette) else c.COLORS_LIGHT


def apply(app):
    """Fusion sieht auf jedem System gleich aus. Unter Windows 11 wären die Knöpfe sonst weiß."""
    translator = QTranslator(app)
    if translator.load(c.LANGUAGE_FILE, QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name(c.ICON_FILE))))
    app.setStyle("Fusion")
    palette = app.palette()
    chosen = colors(palette)
    text = palette.color(QPalette.ColorRole.Text)
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        palette.setColor(group, QPalette.ColorRole.Highlight, QColor(chosen["cell"]))
        palette.setColor(group, QPalette.ColorRole.HighlightedText, text)
    app.setPalette(palette)
    app.setStyleSheet(_STYLE.format(**chosen))


class RowDelegate(QStyledItemDelegate):
    """Färbt ganze Zeilen: unter dem Mauszeiger und bei markierten Zellen."""

    def __init__(self, view):
        super().__init__(view)
        self._view = view
        self._hover = QPersistentModelIndex()

    def set_hover(self, index):
        index = QPersistentModelIndex(index.siblingAtColumn(0))
        if index != self._hover:
            self._hover = index
            self._view.viewport().update()

    def row_color(self, index):
        """Farbe der Zeile oder None."""
        chosen = colors(self._view.palette())
        selection = self._view.selectionModel()
        if selection and selection.rowIntersectsSelection(index.row(), index.parent()):
            return QColor(chosen["row"])
        if self._hover.isValid() and QPersistentModelIndex(index.siblingAtColumn(0)) == self._hover:
            return QColor(chosen["hover"])
        return None

    def paint(self, painter, option, index):
        color = self.row_color(index)
        if color and option.state & QStyle.StateFlag.State_Selected and not self._view.whole_rows:
            color = QColor(colors(self._view.palette())["cell"])
        if color:
            painter.fillRect(option.rect, color)
        # den Hintergrund hat die Zeile schon, der Stil soll nichts darüber malen
        option.state &= ~(QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver)
        super().paint(painter, option, index)
