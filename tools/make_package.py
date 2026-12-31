"""Baut ein Paket, das ohne Python läuft, prüft den Start und packt es als ZIP nach dist/.

Aufruf im Projektordner, gebraucht wird PyInstaller:
    python tools/make_package.py

Gebaut wird immer für das System, auf dem das Skript läuft.
"""

import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rega_inspektor import __version__                      # noqa: E402
from rega_inspektor.constants import APP_NAME, ICON_FILE    # noqa: E402
from rega_inspektor.history import history_path             # noqa: E402

WINDOWS = sys.platform == "win32"
DIST = ROOT / "dist"
FOLDER = DIST / APP_NAME
PROGRAM = FOLDER / (APP_NAME + (".exe" if WINDOWS else ""))
EXTRA_FILES = ("LICENSE", "NOTICE", "README.md")
LICENSES = "licenses"
START_TIMEOUT_S = 60
RUN_ON_S = 5                    # so lange muss das Programm danach noch laufen


def build():
    icon = Path("rega_inspektor") / ICON_FILE
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
                    "--name", APP_NAME, "--icon", str(icon), "--add-data", f"{icon}:rega_inspektor",
                    f"{APP_NAME}.pyw"], cwd=ROOT, check=True)
    for name in EXTRA_FILES:
        shutil.copy(ROOT / name, FOLDER)
    shutil.copytree(ROOT / LICENSES, FOLDER / LICENSES)


def check_start():
    """Beim Aufbau des Hauptfensters entsteht die Historie. Fehlt sie, kam es nicht so weit.

    Nur auf den Prozess zu achten reicht nicht: Nach einem Fehler beim Start läuft er unter
    Windows weiter und zeigt die Fehlermeldung.
    """
    history = Path(history_path())
    if history.exists():
        print("Startprüfung übersprungen, hier gibt es schon eine Historie:", history)
        return
    process = subprocess.Popen([str(PROGRAM)], cwd=DIST)
    try:
        deadline = time.monotonic() + START_TIMEOUT_S
        while not history.exists():
            if process.poll() is not None or time.monotonic() > deadline:
                sys.exit("Das gebaute Programm startet nicht.")
            time.sleep(0.5)
        time.sleep(RUN_ON_S)
        if process.poll() is not None:
            sys.exit("Das gebaute Programm beendet sich gleich wieder.")
    finally:
        process.kill()
        process.wait()
    print("Startprüfung bestanden")


def pack():
    system = "Windows" if WINDOWS else platform.system()
    name = f"{APP_NAME}_{__version__}_{system}_{platform.machine().lower().replace('amd64', 'x86_64')}"
    target = DIST / f"{name}.zip"
    target.unlink(missing_ok=True)
    if WINDOWS:
        shutil.make_archive(str(DIST / name), "zip", DIST, APP_NAME)
    else:                       # zip erhält Verknüpfungen und Ausführungsrechte
        subprocess.run(["zip", "-qry", str(target), APP_NAME], cwd=DIST, check=True)
    print(target.name, f"{os.path.getsize(target) / 1e6:.0f} MB")


if __name__ == "__main__":
    build()
    check_start()
    pack()
