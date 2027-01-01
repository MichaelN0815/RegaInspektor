"""Zerlegt die Protokolle der CCU in Einträge. Die Texte sind fremd, hier wird nur gelesen."""

import re
from dataclasses import dataclass

ERROR, WARNING, OTHER = range(3)            # Gewicht einer Stufe
_WEIGHTS = {**dict.fromkeys(("emerg", "panic", "alert", "crit", "fatal", "err", "error"), ERROR),
            **dict.fromkeys(("warn", "warning"), WARNING)}
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# Jan  1 13:11:31 ccu3 user.warn ReGaHss[123]: Text
_SYSLOG_RE = re.compile(r"([A-Z][a-z]{2}) +(\d{1,2}) (\d\d:\d\d:\d\d) (?:\S+ )?[a-z]+\d?\.([a-z]+) ([^\s:\[]+)"
                        r"(?:\[\d+\])?:? ?(.*)")
# 2027-01-01 13:11:31,120 de.eq3.Klasse WARN  [Thread] Text
_JAVA_RE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)[,.]\d+ (.*?)\b([A-Z]{4,5}) +(.*)")
_JAVA_SOURCE = "HMIPServer"


@dataclass
class LogEntry:
    time: str
    source: str
    level: str
    text: str

    @property
    def weight(self):
        return _WEIGHTS.get(self.level, OTHER)


def _syslog_time(match, today):
    """Dem Syslog fehlt das Jahr. Was nach heute läge, stammt aus dem vorigen."""
    if match[1] not in _MONTHS:
        return ""
    day = f"{_MONTHS.index(match[1]) + 1:02d}-{int(match[2]):02d}"
    year = int(today[:4]) - (day > today[5:])
    return f"{year}-{day} {match[3]}"


def parse(lines, today):
    """Einträge einer Datei, today = Datum der CCU als JJJJ-MM-TT.

    Zeilen ohne eigene Zeit gehören zum Eintrag davor, etwa bei Java-Fehlern. Am Anfang
    fallen sie weg, dort ist die Datei mitten in einer Zeile abgeschnitten.
    """
    entries = []
    for line in lines:
        if (match := _SYSLOG_RE.fullmatch(line)) and (time := _syslog_time(match, today)):
            entries.append(LogEntry(time, match[5], match[4], match[6]))
        elif match := _JAVA_RE.fullmatch(line):
            entries.append(LogEntry(match[1], _JAVA_SOURCE, match[3].lower(), match[2] + match[4]))
        elif entries and line.strip():
            entries[-1].text += "\n" + line
    return entries
