"""Startet den Rega-Inspektor."""

import ctypes
import sys

from PyQt6.QtWidgets import QApplication

from rega_inspektor import theme
from rega_inspektor.constants import APP_NAME, APP_TITLE
from rega_inspektor.mainwindow import MainWindow


def main():
    if sys.platform == "win32":     # sonst zeigt die Taskleiste das Symbol von Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    theme.apply(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
