"""Aussehen: Symbol, Farbschema, Schriftgröße, Kopfzeile, Knöpfe, Farben für Auswahl und Mauszeiger, deutsche Texte von Qt."""

from pathlib import Path

from PyQt6.QtCore import QLibraryInfo, QPersistentModelIndex, QSize, Qt, QTranslator
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPainter, QPalette
from PyQt6.QtWidgets import QApplication, QCheckBox, QStyle, QStyledItemDelegate, QStyleOptionButton, QWidget

from . import constants as c


# ">" statt Leerzeichen, sonst gilt die Schriftfarbe auch für die Tooltips der Kopfzeile.
# combobox-popup: Fusion legt sonst den gewählten Eintrag über das Feld, die Liste geht dann nach oben auf.
# font-size: Windows gibt diesen Elementen eine eigene Schrift, die sonst vor der eingestellten gilt.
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
QLabel[failed="true"] {{ background: {error}; }}
QAbstractItemView, QHeaderView, QMenu, QStatusBar {{ font-size: {size}pt; }}
"""


def header():
    """Leere Kopfzeile in der Akzentfarbe."""
    widget = QWidget()
    widget.setObjectName("header")
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    return widget


def refresh_key():
    """F5, auf dem Mac Cmd+R."""
    return (QKeySequence.keyBindings(QKeySequence.StandardKey.Refresh)[:1] or [QKeySequence("F5")])[0]


def key_text(key):
    return key.toString(QKeySequence.SequenceFormat.NativeText)


def system_font():
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)


def default_font_size():
    """Schriftgröße, die das System vorgibt, in Punkt."""
    return round(system_font().pointSizeF())


def font_size():
    return round(QApplication.font().pointSizeF())


def _set_style():
    """Erst mit einem neu gesetzten Stylesheet kommen Schrift und Farben bei allen Elementen an."""
    app = QApplication.instance()
    app.setStyleSheet("")
    app.setStyleSheet(_STYLE.format(size=f"{app.font().pointSizeF():g}", **colors(app.palette())))


def set_font_size(size):
    if size != font_size():
        font = QFont(QApplication.font())
        font.setPointSize(size)
        QApplication.setFont(font)
        _set_style()


def fixed_font():
    """Schrift mit festen Breiten, wächst mit der eingestellten Größe mit."""
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSizeF(font.pointSizeF() * font_size() / default_font_size())
    return font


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
    set_scheme(c.SCHEMES[0][0])


def _fixed_palette(values):
    role = QPalette.ColorRole
    palette = QPalette(QColor(values["button"]), QColor(values["window"]))
    text = QColor(values["text"])
    for part in (role.WindowText, role.Text, role.ButtonText, role.ToolTipText):
        palette.setColor(part, text)
        palette.setColor(QPalette.ColorGroup.Disabled, part, QColor(values["disabled"]))
    for part, name in ((role.Base, "base"), (role.AlternateBase, "alternate"), (role.ToolTipBase, "tooltip"),
                       (role.PlaceholderText, "hint"), (role.Link, "link"), (role.LinkVisited, "link")):
        palette.setColor(part, QColor(values[name]))
    return palette


def set_scheme(scheme):
    """Farben für einen Eintrag aus SCHEMES, wirkt sofort."""
    app = QApplication.instance()
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):        # ab Qt 6.8, färbt auch die Titelleiste
        hints.setColorScheme({"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(
            scheme, Qt.ColorScheme.Unknown))
    app.setPalette(QPalette())                  # zurück zu den Farben des Systems
    palette = {"light": _fixed_palette(c.PALETTE_LIGHT), "dark": _fixed_palette(c.PALETTE_DARK)}.get(
        scheme, app.palette())
    chosen = colors(palette)
    text = palette.color(QPalette.ColorRole.Text)
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        palette.setColor(group, QPalette.ColorRole.Highlight, QColor(chosen["cell"]))
        palette.setColor(group, QPalette.ColorRole.HighlightedText, text)
    app.setPalette(palette)
    _set_style()


class CheckBox(QCheckBox):
    """Mit sichtbarem Rahmen, Fusion zeichnet ihn auf dunklem Grund fast schwarz."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if is_dark(self.palette()):
            option = QStyleOptionButton()
            self.initStyleOption(option)
            box = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
            painter = QPainter(self)
            painter.setPen(QColor(colors(self.palette())["button_border"]))
            painter.drawRect(box.adjusted(0, 0, -1, -1))
            painter.end()


INACTIVE = Qt.ItemDataRole.UserRole + 60    # Zeile in grauer Schrift, steht in Spalte 0


class RowDelegate(QStyledItemDelegate):
    """Färbt ganze Zeilen: unter dem Mauszeiger und bei markierten Zellen."""

    def __init__(self, view):
        super().__init__(view)
        self._view = view
        self._hover = QPersistentModelIndex()
        self.row_percent = c.ROW_PERCENTS[0]

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.siblingAtColumn(0).data(INACTIVE):
            option.palette.setColor(QPalette.ColorRole.Text, QColor(colors(self._view.palette())["inactive"]))

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), size.height() * self.row_percent // 100)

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
