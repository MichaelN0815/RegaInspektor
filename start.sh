#!/bin/sh
# Startet den Rega-Inspektor unter Linux und macOS. Beim ersten Mal entsteht im
# Programmordner eine eigene Python-Umgebung (.venv), das System bleibt unberührt.
cd "$(dirname "$0")" || exit 1
VENV=.venv

fail() {
  echo "$1" >&2
  exit 1
}

PYTHON=""
for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    PYTHON=$candidate
    break
  fi
done
[ -n "$PYTHON" ] || fail "Python 3.10 oder neuer wurde nicht gefunden."

# neu installieren, wenn sich requirements.txt geändert hat
if ! cmp -s requirements.txt "$VENV/requirements.txt"; then
  echo "Installiere die benötigten Pakete ..."
  "$PYTHON" -m venv "$VENV" ||
    fail "Die Python-Umgebung ließ sich nicht anlegen. Unter Debian/Ubuntu fehlt oft: sudo apt install python3-venv"
  "$VENV/bin/python" -m pip install --quiet --upgrade pip
  "$VENV/bin/python" -m pip install --quiet -r requirements.txt ||
    fail "Die Pakete ließen sich nicht installieren."
  cp requirements.txt "$VENV/requirements.txt"
fi

# ohne diese Bibliothek startet Qt unter X11 nicht
if [ "$(uname -s)" = Linux ] && [ -z "$WAYLAND_DISPLAY" ] &&
   ! PATH="$PATH:/sbin:/usr/sbin" ldconfig -p 2>/dev/null | grep -q libxcb-cursor; then
  echo "Hinweis: Startet das Programm nicht, fehlt libxcb-cursor." >&2
  echo "  Debian/Ubuntu: sudo apt install libxcb-cursor0" >&2
  echo "  Fedora:        sudo dnf install xcb-util-cursor" >&2
  echo "  Arch:          sudo pacman -S xcb-util-cursor" >&2
fi

exec "$VENV/bin/python" RegaInspektor.pyw
