# Rega-Inspektor V1.030
![Downloads](https://img.shields.io/github/downloads/MichaelN0815/RegaInspektor/total?style=flat-square&color=blue) ![GitHub Downloads (all assets, latest release)](https://img.shields.io/github/downloads/MichaelN0815/RegaInspektor/latest/total)

Zeigt die Objekte der ReGa einer oder mehrerer CCUs (OpenCCU, CCU3) mit ihren Eigenschaften an: Geräte mit Kanälen und Datenpunkten, Systemvariablen, Programme, Räume, Gewerke und mehr. Auf Wunsch zeichnet er Meldungen live auf. Läuft unter Windows, Linux und macOS.

<img width="1920" height="1032" alt="grafik" src="https://github.com/user-attachments/assets/d679d902-2b3c-4720-ae7b-7767924dd1d9" />


## Installation

### Ohne Python

Für Windows und Linux (64 Bit, x86) gibt es fertige Pakete unter [Releases](https://github.com/MichaelN0815/RegaInspektor/releases). Python und Qt sind darin enthalten, installiert wird nichts.

- **Windows:** `RegaInspektor_..._Windows_x86_64.zip` entpacken und `RegaInspektor.exe` starten. Windows fragt beim ersten Mal eventuell nach, weil die Datei aus dem Internet stammt und nicht signiert ist. Das lässt sich vermeiden: vor dem Entpacken Rechtsklick auf die ZIP, "Eigenschaften", unten "Zulassen" anhaken.
- **Linux:** `RegaInspektor_..._Linux_x86_64.zip` entpacken und im Ordner `./RegaInspektor` starten. Das System muss mindestens so neu sein wie Debian 12 oder Ubuntu 24.04.

Die Datei und der Ordner `_internal` gehören zusammen und müssen nebeneinander liegen bleiben.

### Mit Python

Benötigt wird der Quelltext und Python 3.10 oder neuer. Den Rest installiert der erste Start.

- **Windows:** `start.bat`
- **Linux:** `./start.sh`
- **macOS:** `start.command`, beim ersten Mal per Rechtsklick und "Öffnen"

Unter Linux und macOS entsteht dafür eine eigene Python-Umgebung im Ordner `.venv`.

## Verbindung

- "CCUs verwalten ...": Name, IP-Adresse, Benutzer und Kennwort eintragen. Gemeint ist die Anmeldung der WebUI, nicht SSH. Der Benutzer braucht auf der CCU Administratorrechte.
- "Im Netz suchen ..." findet CCUs im selben Netz per SSDP (UPnP). Auf dem Mac muss dafür eventuell der Zugriff auf das lokale Netzwerk erlaubt werden, unter Linux kann eine Firewall die Antworten verwerfen.
- Der Zugriff läuft über die JSON-API der WebUI (Port 80 oder 443). Port 8181 muss nicht freigegeben sein. Ein anderer Port geht mit `Adresse:Port`.
- Ohne HTTPS geht das Kennwort unverschlüsselt durchs Netz, wie bei der WebUI über `http://`.
- Je verbundener CCU ist eine Sitzung belegt, beim Beenden wird sie abgemeldet.

## Bedienung

- Links Typ wählen und auf einen Eintrag klicken, rechts stehen die Eigenschaften.
- Suche links und rechts: Pfeile (auch Pfeiltasten und Enter im Feld) springen zum nächsten Treffer, das Trichtersymbol blendet alles andere aus. `temp|humidity` findet alles, was einen der beiden Begriffe enthält. Links lädt der erste Suchbegriff noch fehlende Datenpunkte und Programmteile nach.
- Ein Doppelklick rechts auf eine Zeile mit genau einem Verweis öffnet das Objekt, "Zurück" führt wieder hin.
- Bedingungen mit Zeitmodul zeigen dessen Einstellung im Klartext, der Tooltip auch Serienmuster und Gültigkeit.
- Strg+C (Mac: Cmd+C) kopiert die markierten Zellen, das Kontextmenü auch ganze Zeilen und alles. Lange Texte wie Skripte stehen ungekürzt unter "Voller Wert".
- Die Eigenschaften stehen nach Bedeutung sortiert, das Wichtigste zuerst. Ein Klick auf die Überschrift "Eigenschaft" sortiert alphabetisch, ein zweiter stellt die Ausgangsreihenfolge wieder her.
- Die Spaltenbreiten links merkt sich das Programm für jeden Typ getrennt.
- Inaktive Programme stehen links in grauer Schrift.
- "noch kein Wert" heißt: Die ReGa hat von diesem Gerätedatenpunkt seit ihrem Start noch nichts bekommen. Der Inspektor fragt dann nicht beim Gerät nach.
- "Ansicht ..." ändert Farben (hell, dunkel oder wie das System), Schriftgröße und Zeilenhöhe, zu sehen ist es sofort.
- "Schreiben erlauben" ist nach jedem Start aus. Schreibbare Zeilen haben einen `*`, ein Doppelklick öffnet die Eingabe.

### Fehlerprotokoll

"Fehlerprotokoll ..." zeigt in einem eigenen Fenster die letzten Meldungen aus `messages` und `hmserver.log` der gewählten CCU, nach Zeit sortiert, die neuesten unten. Eingrenzen lässt es sich nach Stufe und mit dem Suchfeld. Gelesen wird beim Öffnen und mit "Aktualisieren", von jeder Datei höchstens die letzten 256 KB.

### Skript testen

"Skript testen ..." öffnet ein eigenes Fenster und führt das Skript auf der gewählten CCU aus (Strg+Enter). Vorher läuft die Syntaxprüfung der ReGa, bei einem Fehler wird nichts ausgeführt und der Cursor springt an die Stelle. Darunter stehen die Ausgabe und die Endwerte der Skriptvariablen. Nach `quit` oder einem Laufzeitfehler fehlen die Variablen. Ein Skript kann Werte ändern und Geräte schalten, auch wenn "Schreiben erlauben" aus ist. Mit "Import" und "Export" lässt sich das Skript als `.hm`-Datei laden und speichern. Von selbst gespeichert wird es nicht, es bleibt nur bis zum Beenden des Programms im Fenster.

### Live mit Historie

Nach jedem Start aus, braucht ReGaHss ab R1.00.0388.0278. Eingeschaltet kommt für jede Meldung der Auswahl eine Zeile dazu. Mit der Auswahl wechselt auch, was aufgezeichnet wird. "Beobachten" im Kontextmenü links zeichnet einen Datenpunkt oder eine Systemvariable immer mit auf. Beim Start werden die letzten 20000 Einträge wieder geladen, nach 90 Tagen werden sie gelöscht.

## Gespeicherte Daten

| | Windows | Linux | macOS |
|---|---|---|---|
| Einstellungen | Registry, `HKCU\Software\RegaInspektor` | `~/.config/RegaInspektor` | `~/Library/Preferences` |
| Historie | `%LOCALAPPDATA%\RegaInspektor` | `~/.local/share/RegaInspektor` | `~/Library/Application Support/RegaInspektor` |
| Kennwort (nur auf Wunsch) | mit DPAPI verschlüsselt in der Registry | Schlüsselbund (GNOME, KDE) | Schlüsselbund |

Gibt es unter Linux keinen Schlüsselbund, wird das Kennwort nicht gespeichert und bei jedem Start abgefragt.

## Anpassen

Alle Einstellwerte stehen in `rega_inspektor/constants.py`, die Eigenschaften je Objekttyp in `rega_inspektor/catalog.py`, die Version in `rega_inspektor/__init__.py`.

Die Pakete ohne Python baut GitHub bei jedem veröffentlichten Release (`.github/workflows/release.yml`). Selbst bauen geht mit `pip install -r requirements.txt pyinstaller` und `python tools/make_package.py`, immer für das System, auf dem man baut.

## Lizenz

Freie Software unter der [GNU GPL, Version 3](LICENSE) oder neuer. Kurz gesagt:

- Jeder darf das Programm nutzen, ändern und weitergeben, auch in Firmen.
- Wer es weitergibt, auch geändert, muss den Quelltext mitliefern und dieselbe Lizenz verwenden.
- Der Hinweis auf dieses Repository muss dabei erhalten bleiben, im Quelltext und im Info-Dialog (Zusatzbedingung nach Abschnitt 7b, siehe [NOTICE](NOTICE)).
- Es gibt keine Gewährleistung.

Die Klartexte der Zeitmodule (`rega_inspektor/timemodule.py`) sind in Python nachgebaut. Vorlage waren die HomeMatic-Skripte `system.fn` und `programs.fn` der WebUI aus [OpenCCU-Base](https://github.com/OpenCCU/OpenCCU-Base), die unter der [Apache License 2.0](licenses/Apache-2.0.txt) steht.

Die Oberfläche nutzt [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL v3) und Qt. Beides wird bei der Installation geladen und liegt nicht in diesem Repository. Die fertigen Pakete enthalten es, siehe [NOTICE](NOTICE).

Dies ist ein privates Projekt und keines von eQ-3 oder OpenCCU.
