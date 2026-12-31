"""Zeitmodule im Klartext, Aufbau und Wortlaut wie in der WebUI.

Vorlage sind system.fn::TmToString() (Text in der Bedingung) und
programs.fn::PrintTimeModule() (Serienmuster und Gültigkeit) aus OpenCCU-Base
(https://github.com/OpenCCU/OpenCCU-Base, Apache License 2.0), nach Python
übertragen und geändert, siehe NOTICE und licenses/Apache-2.0.txt.
"""

from . import catalog

# Uhrzeiten und Tage formatiert die ReGa selbst, sie kennt die Zeitzone der CCU
CLOCK = "%H:%M:%S"
DAY = "%d.%m.%Y"

# Zahlenfelder: Methode und Ersatzwert, falls die ReGa sie noch nicht kennt
NUMBERS = {
    "TimerType": 0, "TimeSeconds": 0, "CalDuration": 0, "SunOffsetType": 0, "CalStartOffset": 0,
    "CalEndOffset": 0, "CalStartEarliest": -1, "CalStartLatest": -1, "CalEndEarliest": -1,
    "CalEndLatest": -1, "CalRandomOffset": 0, "CalRepetitionCount": 0, "CalRepetitionValue": 0,
    "Period": 0, "Weekdays": 0, "EndSeconds": 0,
}
METHODS = tuple(NUMBERS) + ("CalEndAtSunrise", "Time", "Begin", "End", "CalRepeatTime")

_PERIODIC, _WEEKLY, _MONTHLY, _YEARLY, _CAL_ONCE, _DAILY = (
    next(int(key) for key, text in catalog.VALUE_TEXTS["TimerType"].items() if text == name)
    for name in ("ttPeriodic", "ttCalWeekly", "ttCalMonthly", "ttCalYearly", "ttCalOnce",
                 "ttCalDaily"))
_TYPE_TEXTS = {_CAL_ONCE: "Einmalig", _PERIODIC: "Periodisch", _DAILY: "Täglich",
               _WEEKLY: "Wöchentlich", _MONTHLY: "Monatlich", _YEARLY: "Jährlich"}
_SUNRISE_TYPES, _SUNSET_TYPES = (1, 2, 3), (4, 5, 6)
_DAYS = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
_ALL_DAYS, _WEEKEND = 127, 96
_NTH = ("", "ersten", "zweiten", "dritten", "vierten", "fünften", "letzten")
_MONTHS = ("", "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
           "Oktober", "November", "Dezember")


def parse(row):
    """Felder aus der Abfrage in der Reihenfolge von METHODS + ("until",)."""
    values = dict(zip(METHODS + ("until",), row))
    for name, default in NUMBERS.items():
        try:
            values[name] = int(float(values[name]))
        except ValueError:
            values[name] = default
    values["CalEndAtSunrise"] = values["CalEndAtSunrise"] == "true"
    return values


def _pick(texts, index):
    return texts[index] if 0 <= index < len(texts) else ""


def _clock(seconds, with_seconds):
    text = f"{seconds // 3600 % 24:02d}:{seconds // 60 % 60:02d}"
    return f"{text}:{seconds % 60:02d}" if with_seconds else text


def _astro_edge(name, offset, earliest, latest, with_seconds):
    """Anfang oder Ende eines Astro-Bereichs mit Versatz und Grenzen."""
    if 0 <= earliest == latest:
        return _clock(earliest, with_seconds)
    minutes = int(offset / 60)
    text = name + (f" {minutes:+d} min" if minutes else "")
    if earliest >= 0:
        text += f", nicht vor {_clock(earliest, with_seconds)}"
    if latest >= 0:
        text += f", nicht nach {_clock(latest, with_seconds)}"
    return text


def summary(v):
    """Eine Zeile wie in der Bedingung des Programmeditors."""
    parts = [_TYPE_TEXTS.get(v["TimerType"], "")]
    duration, sun = v["CalDuration"], v["SunOffsetType"]
    if sun in _SUNRISE_TYPES + _SUNSET_TYPES:
        parts.append("tagsüber" if sun in _SUNRISE_TYPES else "nachts")
        parts.append(_astro_range(v, duration, sun))
    elif not v["TimeSeconds"] and not duration:
        parts.append("Ganztägig")
    else:
        length = len("HH:MM:SS") if v["TimeSeconds"] % 60 or duration % 60 else len("HH:MM")
        parts.append(f"{'von' if duration else 'um'} {v['Time'][:length]} Uhr")
        if duration:
            parts.append(f"bis {v['until'][:length]} Uhr")
    if v["CalRandomOffset"] > 0:
        parts.append(f"zufällig ±{v['CalRandomOffset']} s")
    parts.append(f"beginnend am {v['Begin']}")
    if v["CalRepetitionCount"]:
        parts.append(f"mit {v['CalRepetitionCount']} Wiederholungen")
    elif v["End"]:
        parts.append(f"bis zum {v['End']}")
    return " ".join(filter(None, parts))


def _astro_range(v, duration, sun):
    limits = [v[name] for name in ("CalStartEarliest", "CalStartLatest", "CalEndEarliest", "CalEndLatest")]
    begin, end = "Sonnenaufgang", "Sonnenuntergang"
    end_at_sunrise = v["CalEndAtSunrise"] and sun in _SUNRISE_TYPES
    if sun in _SUNSET_TYPES:
        begin, end = end, begin
    elif end_at_sunrise:
        end = begin
    if not (v["CalStartOffset"] or v["CalEndOffset"] or duration or end_at_sunrise or max(limits) >= 0):
        return ""
    with_seconds = any(limit % 60 for limit in limits if limit > 0)
    start_text = _astro_edge(begin, v["CalStartOffset"], *limits[:2], with_seconds)
    if duration:
        return f"({start_text} für {int(duration / 60)} min)"
    return f"({start_text} bis {_astro_edge(end, v['CalEndOffset'], *limits[2:], with_seconds)})"


def pattern(v):
    """Serienmuster, vor allem mit den Wochentagen."""
    kind, period, every, days = (v[name] for name in
                                 ("TimerType", "Period", "CalRepetitionValue", "Weekdays"))
    day = next((name for bit, name in enumerate(_DAYS) if days == 1 << bit), "")
    if kind == _CAL_ONCE:
        return f"einmalig am: {v['CalRepeatTime']}"
    if kind == _PERIODIC:
        for size, unit in ((3600, "Stunden"), (60, "Minuten")):
            if period >= size and period % size == 0:
                return f"Zeitintervall, alle {period // size} {unit}"
        return f"Zeitintervall, alle {period} Sekunden"
    if kind == _DAILY:
        if every:
            return f"täglich, alle {every} Tage"
        if not days:
            return "täglich, jeden Tag"
        return ("täglich, am Wochenende (Sa., So.)" if days == _WEEKEND
                else "täglich, jeden Tag, außer am Wochenende (Mo. bis Fr.)")
    if kind == _WEEKLY:
        days = days & _ALL_DAYS or _ALL_DAYS        # ohne Auswahl gilt jeder Tag
        names = " ".join(name for bit, name in enumerate(_DAYS) if days & 1 << bit)
        return f"wöchentlich, alle {every} Wochen {names}" if every else f"wöchentlich, jede Woche am: {names}"
    if kind == _MONTHLY:
        if days:
            return f"monatlich, jeden {_pick(_NTH, period)} {day} jedes {every}. Monats"
        if period:
            return f"monatlich, am {period}. Tag jedes {every}. Monats"
        return f"monatlich, am letzten Tag jedes {every or 1}. Monats"
    if kind == _YEARLY:
        month = _pick(_MONTHS, every)
        return (f"jährlich, am {_pick(_NTH, period)} {day} im {month}" if days
                else f"jährlich, jeden {period}. {month}")
    return ""


def validity(v):
    text = f"Beginn: {v['Begin']}, "
    if v["CalRepetitionCount"]:
        return text + f"endet nach {v['CalRepetitionCount']} Terminen"
    return text + (f"endet am: {v['End']}" if v["EndSeconds"] else "kein Enddatum")


def describe(v):
    """Mehrzeiliger Text für den Tooltip."""
    return "\n".join(filter(None, (summary(v), pattern(v), validity(v))))
