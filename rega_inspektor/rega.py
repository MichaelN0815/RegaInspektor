"""Skripte für die ReGa und das Auswerten ihrer Antworten.

Jedes Feld kommt UriEncode()-kodiert zurück. Tab und Zeilenumbruch können damit
als Trennzeichen dienen, egal was in Namen oder Werten steht.
"""

import html
import re
import secrets
from dataclasses import dataclass, field
from urllib.parse import unquote_to_bytes

from . import catalog, constants as c, logfile, timemodule
from .jsonapi import CcuError, ConnectionFailed

END_MARK = "."
_ID_RE = re.compile(r"^\d+$")
_BUILD_RE = re.compile(r"R\d+\.\d+\.\d+\.(\d+)")
_SYNTAX_RE = re.compile(r"Error\s+\d+\s+at\s+row\s+(\d+)\s+col\s+(\d+)\s*(?:near\s*\^)?(.*)")
_VARIABLE_RE = re.compile(
    r"\b(boolean|integer|real|string|time|object|idarray|xml|var)\s+([A-Za-z_]\w*)", re.ASCII)
_OBJ_RE = re.compile(r"<obj>(.*?)</obj>", re.S)


class UnknownClient(CcuError):
    """ReGa kennt den Abo-Client nicht (mehr)."""


@dataclass
class ObjectInfo:
    id: str
    type: str
    name: str
    info: str = ""
    value: str = ""
    text: str = ""
    time: str = ""
    unit: str = ""
    labels: tuple = ("", "", "")        # ValueName0, ValueName1, ValueList
    kind: str = ""                      # Typ einer Systemvariablen: Logik, Werte, Text ...
    hint: str = ""                      # Klartext des (verwendeten) Zeitmoduls
    inactive: bool = False              # abgeschaltetes Programm
    no_value: bool = False              # Gerätedatenpunkt ohne Wert, text ist dann catalog.NO_VALUE

    def text_for(self, value):
        """Klartext zu einem anderen Wert desselben Objekts."""
        return value_text(value, *self.labels)


@dataclass
class Property:
    name: str
    value: str
    text: str = ""
    kind: str = catalog.PLAIN
    refs: list = field(default_factory=list)        # ObjectInfo
    children: list = field(default_factory=list)    # Property
    live_id: str = ""                               # ID, wenn der Wert abonnierbar ist
    time: str = ""
    hint: str = ""
    group: bool = False         # Überschrift mit Unterzeilen, auch wenn es gerade keine gibt


@dataclass
class ObjectDetails:
    info: ObjectInfo
    properties: list
    live_ids: list


@dataclass
class Change:
    id: str
    time: str
    value: str


@dataclass
class ScriptResult:
    output: str = ""
    variables: list = field(default_factory=list)   # [(Name, Typ, Wert)]
    complete: bool = True                           # False: quit oder Laufzeitfehler
    error: str = ""                                 # Syntaxfehler, das Skript lief nicht
    row: int = 0                                    # Stelle des Fehlers, ab 1
    column: int = 0


# --- Kodierung ----------------------------------------------------------------

def decode_bytes(raw):
    """ReGa speichert ISO-8859-1, manche Schnittstellen liefern aber UTF-8."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _decode(text):
    return decode_bytes(unquote_to_bytes(text))


def _redecode(text):
    """Wie decode_bytes() für Text, den die CCU schon als ISO-8859-1 gelesen hat."""
    try:
        return decode_bytes(text.encode("latin-1"))
    except UnicodeEncodeError:
        return text


def quote(text):
    """Text als Zeichenkette in einem ReGa-Skript."""
    try:
        text.encode("latin-1")
    except UnicodeEncodeError as err:
        raise CcuError(f"Das Zeichen \"{text[err.start]}\" kann die ReGa nicht speichern "
                       "(nur ISO-8859-1).") from err
    for char, escape in (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"), ("\r", "\\r"), ("\t", "\\t")):
        text = text.replace(char, escape)
    if any(ord(char) < 32 for char in text):
        raise CcuError("Steuerzeichen sind nicht erlaubt.")
    return f'"{text}"'


def check_id(value):
    value = str(value)
    if not _ID_RE.match(value):
        raise CcuError(f"Ungültige Objekt-ID: {value}")
    return value


def valid_ids(text):
    """IDs aus einer Liste der ReGa, ohne Platzhalter für "kein Objekt"."""
    return [i for i in re.split(r"[\s,;]+", text) if _ID_RE.match(i) and i not in c.INVALID_IDS]


def clean_value(value, value_type):
    """Gleiche Schreibweise für Werte aus Abfragen und aus dem Abo."""
    if value_type == catalog.IVT_BINARY and value in ("0", "1"):
        return "true" if value == "1" else "false"
    if re.match(r"^-?\d+\.\d{6}$", value):
        return value.rstrip("0").rstrip(".") if value_type == catalog.IVT_FLOAT else value
    return value


def value_text(value, name0, name1, entries):
    """Klartext zu Logikwerten und Wertelisten."""
    if value in ("true", "false"):
        name = name1 if value == "true" else name0
        return "" if name in ("", "0", "1", "true", "false") else name
    entries = entries.split(";") if entries else []
    if value.isdigit() and int(value) < len(entries):
        return entries[int(value)]
    return ""


def _syntax_error(text):
    match = _SYNTAX_RE.search(text)
    if not match:
        return ScriptResult(error=text)
    row, column, near = match.groups()
    return ScriptResult(error=f"Syntaxfehler in Zeile {row}, Spalte {column}, bei: {near.strip()}",
                        row=int(row), column=int(column))


def with_unit(value, unit):
    return f"{value} {unit}".strip() if value else ""


def time_and_text(time, text):
    return " | ".join(filter(None, ("nie" if catalog.is_never(time) else time, text)))


# Vor dem Lesen der Eigenschaften aus catalog.ASKS_DEVICE zu prüfen
_HAS_VALUE = "o.Timestamp().ToInteger()!=0"


# --- Abfragen -----------------------------------------------------------------

class Rega:
    """Lesen, Schreiben und Abonnieren über ReGa.runScript."""

    def __init__(self, api):
        self.api = api
        self.build = ""
        self._known = None          # Methoden, die diese ReGa kennt

    def run(self, script, timeout=c.HTTP_TIMEOUT_S):
        result = self.api.call("ReGa.runScript", timeout=timeout, script=script)
        return result if isinstance(result, str) else ""

    def test_script(self, script):
        """Prüft ein Skript, führt es aus und liest danach seine Variablen.

        ReGa.runScript liefert nur die Ausgabe. Deshalb schreibt ein Anhang am Ende des
        Skripts die Variablen heraus. Nach quit oder einem Laufzeitfehler läuft er nicht.
        """
        types = {name: kind for kind, name in _VARIABLE_RE.findall(script)}
        # Die Namen stehen womöglich in einem Kommentar oder Text. Was es wirklich
        # gibt, sagt die Syntaxprüfung.
        candidates = "\\t".join(types)
        answer = self.run(
            f'string code={quote(script)};string e=system.SyntaxCheck(code);string n;Write(e.UriEncode());'
            f'if(e==""){{foreach(n,"{candidates}"){{'
            'if(system.SyntaxCheck(code#"\\nWrite(\\"\\"#"#n#");")==""){Write("\\t"#n);}}}'
            f'Write("\\t{END_MARK}");').split("\t")
        if answer.pop() != END_MARK:
            raise ConnectionFailed("Die Syntaxprüfung ist fehlgeschlagen.")
        if answer[0]:
            return _syntax_error(_decode(answer[0]))
        names, mark = answer[1:], secrets.token_hex(8)
        values = "".join(f'Write("\\t"#(""#{name}).UriEncode());' for name in names)
        output, found, tail = self.run(f'{script}\nWrite("{mark}");{values}',
                                       c.SCRIPT_TIMEOUT_S).rpartition(mark)
        if not found:
            return ScriptResult(_redecode(tail), complete=False)
        cells = [_decode(cell) for cell in tail.split("\t")[1:]]
        return ScriptResult(_redecode(output), [(name, types[name], value)
                                                for name, value in zip(names, cells)])

    def read_logs(self):
        """Das Ende aller Protokolle: (Einträge nach Zeit sortiert, nicht lesbare Dateien)."""
        # an den Bytes 0 und 255 würde die ReGa die Ausgabe abschneiden
        parts = "".join(f'o="";e="";system.Exec("tail -c {c.LOG_TAIL_BYTES} {path} | tr -d \'\\\\000\\\\377\'",&o,&e);'
                        'Write(o.UriEncode()#"\t"#e.UriEncode()#"\n");' for path in c.LOG_FILES)
        answer = self.run(f'string o;string e;Write(system.Date("%Y-%m-%d")#"\n");{parts}Write("{END_MARK}");')
        today, *files = answer.split("\n")
        if files[-1:] != [END_MARK]:
            raise ConnectionFailed("Das Protokoll ließ sich nicht vollständig lesen.")
        entries, unreadable = [], []
        for path, answer in zip(c.LOG_FILES, files):
            text, _, error = answer.partition("\t")
            if error:
                unreadable.append(path.rpartition("/")[2])
            # zeilenweise dekodieren, die Programme auf der CCU schreiben verschiedene Zeichensätze
            lines = [decode_bytes(raw.rstrip(b"\r")) for raw in unquote_to_bytes(text).split(b"\n")]
            entries += logfile.parse(lines, today)
        return sorted(entries, key=lambda entry: entry.time), unreadable

    def _records(self, script):
        """Führt ein Skript aus, das je Datensatz eine Zeile schreibt."""
        lines = self.run(script + f'\nWrite("{END_MARK}");').split("\n")
        if lines.pop() != END_MARK:
            raise ConnectionFailed("Das Abfrageskript wurde auf der CCU nicht vollständig ausgeführt.")
        return [[_decode(cell) for cell in line.split("\t")] for line in lines]

    # Unbekannte Methoden sind für ReGa ein Syntaxfehler, das ganze Skript läuft
    # dann nicht. Daher einmal je Verbindung aussortieren, was sie nicht kennt.

    def prepare(self):
        self.build = self.run("Write(dom.BuildLabel());").strip()
        if not self.build:
            raise ConnectionFailed("Die ReGa antwortet nicht.")
        self._known = set(self._filter_known(
            sorted({*catalog.all_methods(), *timemodule.METHODS})))

    def system_info(self):
        """Systemname und Firmware der CCU, leer wenn sie nicht zu ermitteln sind."""
        name = self.run('string a;string b;system.Exec("hostname",&a,&b);Write(a);').strip()
        try:
            firmware = str(self.api.call("CCU.getVersion") or "")
        except ConnectionFailed:
            raise
        except CcuError:
            firmware = ""
        return {"name": name, "user": self.api.user, "firmware": firmware, "rega": self.build}

    def _filter_known(self, names):
        calls = "".join(f"Write(o.{name}());" for name in names)
        if self.run(f'object o; if(false){{{calls}}} Write("ok");') == "ok":
            return names
        if len(names) == 1:
            return []
        middle = len(names) // 2
        return self._filter_known(names[:middle]) + self._filter_known(names[middle:])

    @property
    def build_number(self):
        match = _BUILD_RE.search(self.build)
        return int(match.group(1)) if match else 0

    @property
    def can_subscribe(self):
        return self.build_number >= c.LIVE_MIN_BUILD

    def _get(self, method, obj="o"):
        """Ausdruck für eine Eigenschaft, leer wenn die ReGa sie nicht kennt."""
        return f"{obj}.{method}().ToString().UriEncode()" if method in self._known else '""'

    def describe(self, ids):
        """Kurzbeschreibung vieler Objekte: {id: ObjectInfo}."""
        ids = list(dict.fromkeys(check_id(i) for i in ids))
        result = {}
        for start in range(0, len(ids), c.DESCRIBE_CHUNK):
            for row in self._records(self._describe_script(ids[start:start + c.DESCRIBE_CHUNK])):
                row += [""] * (13 - len(row))
                oid, otype, name, info, value, time, unit, vtype, name0, name1, entries, subtype, active = row[:13]
                value = clean_value(value, vtype)
                no_value = otype in catalog.ASKS_DEVICE_TYPES and catalog.is_never(time)
                text = catalog.NO_VALUE if no_value else value_text(value, name0, name1, entries)
                result[oid] = ObjectInfo(oid, otype, name, info, value, text, time,
                                         html.unescape(unit), (name0, name1, entries),
                                         kind=catalog.value_kind(otype, vtype, subtype),
                                         inactive=active == "false", no_value=no_value)
        self._add_time_modules(result)
        return result

    def _add_time_modules(self, infos):
        """Klartext für Zeitmodule und für Bedingungen, die eines verwenden."""
        targets = {oid: oid for oid, info in infos.items() if info.type == "CALENDARDP"}
        conditions = [oid for oid, info in infos.items() if info.type == "SINGLECONDITION"]
        for start in range(0, len(conditions), c.DESCRIBE_CHUNK):
            joined = "\\t".join(conditions[start:start + c.DESCRIBE_CHUNK])
            targets.update(self._records(
                f'string i;object o;object r;foreach(i,"{joined}"){{o=dom.GetObject(i.ToInteger());'
                "if(o){if(o.RightVal1ValType()==ivtObjectId){r=dom.GetObject(o.RightVal1());"
                'if(r){if(r.TypeName()=="CALENDARDP"){Write(i#"\\t"#r.ID()#"\\n");}}}}}'))
        texts = self._time_modules(set(targets.values()))
        for oid, module in targets.items():
            infos[oid].hint = texts.get(module, "")
            infos[oid].info = infos[oid].hint.partition("\n")[0] or infos[oid].info

    def _time_modules(self, ids):
        """Klartext je Zeitmodul: {ID: Text}."""
        def field(name):
            if name not in self._known:
                return 'Write("\\t");'
            if name in ("Time", "Begin", "End", "CalRepeatTime"):
                form = timemodule.CLOCK if name == "Time" else timemodule.DAY
                return f's=o.{name}();if(s!=""){{Write(s.Format("{form}").UriEncode());}}Write("\\t");'
            return f'Write(o.{name}().ToString().UriEncode()#"\\t");'

        fields = "".join(field(name) for name in timemodule.METHODS)
        ids, result = sorted(ids), {}
        for start in range(0, len(ids), c.DESCRIBE_CHUNK):
            joined = "\\t".join(ids[start:start + c.DESCRIBE_CHUNK])
            rows = self._records(
                f'string i;string s;object o;foreach(i,"{joined}"){{o=dom.GetObject(i.ToInteger());'
                f'if(o){{Write(i#"\\t");{fields}'
                "integer e=o.TimeSeconds()+o.CalDuration();"
                f'Write(e.ToTime().Format("{timemodule.CLOCK}").UriEncode()#"\\n");}}}}')
            result.update({row[0]: timemodule.describe(timemodule.parse(row[1:])) for row in rows})
        return result

    def _describe_script(self, ids):
        g = self._get
        dp = "".join(f'Write("\\t"#{part});' for part in (
            g("DPInfo"), g("Value"), g("Timestamp"), g("ValueUnit"), g("ValueType"),
            g("ValueName0"), g("ValueName1"), g("ValueList"), g("ValueSubType")))
        by_type = {
            "DEVICE": f'Write("\\t"#{g("HssType")}#"%20"#{g("Address")});',
            "CHANNEL": f'Write("\\t"#{g("ChnLabel")}#"%20"#{g("Address")}#"\\t\\t"#{g("LastDPActionTime")});',
            "PROGRAM": f'Write("\\t"#{g("PrgInfo")}#"\\t\\t"#{g("ProgramLastExecuteTime")}'
                       f'#"\\t\\t\\t\\t\\t\\t\\t"#{g("Active")});',
            "ENUM": f'Write("\\t"#{g("EnumInfo")});',
            "INTERFACE": f'Write("\\t"#{g("InterfaceUrl")});',
            "RULE": 'if(o.RuleParentID()==o.RuleProgramID()){Write("\\tWENN");}'
                    'else{if(o.ElseIfFlag()){Write("\\tSONST%20WENN");}else{Write("\\tSONST");}}',
            "SINGLECONDITION": 'r=dom.GetObject(o.LeftVal());if(r){Write("\\t"#r.Name().UriEncode());}',
            "SINGLEDESTINATION": 'r=dom.GetObject(o.DestinationDP());'
                                 'if(r){Write("\\t"#r.Name().UriEncode());}'
                                 'else{if(o.DestinationParam()==ivtString){Write("\\tSkript");}}',
        }
        by_type.update({name: dp for name in catalog.VALUE_TYPES})
        guarded = f'w="";if({_HAS_VALUE}){{w={g("Value")};}}' + dp.replace(g("Value"), "w")
        by_type.update({name: guarded for name in catalog.ASKS_DEVICE_TYPES})
        cases = "".join(f'if(t=="{name}"){{{code}}}' for name, code in by_type.items())
        joined = "\\t".join(ids)
        return (f'string i;string t;string w;object o;object r;foreach(i,"{joined}"){{o=dom.GetObject(i.ToInteger());'
                'if(o){t=o.TypeName();Write(i#"\\t"#t#"\\t"#o.Name().UriEncode());'
                f'{cases}Write("\\n");}}}}')

    def list_category(self, container, with_members):
        """Objekte einer Kategorie: (Liste der IDs, {ID: Mitglieder}, {ID: ObjectInfo})."""
        if container not in [entry[1] for entry in catalog.CATEGORIES]:
            raise CcuError("Unbekannte Kategorie")
        members = ""
        if with_members:
            members = ('if(o.TypeName()=="DEVICE"){Write(o.Channels().EnumIDs().UriEncode());}'
                       'else{Write(o.EnumIDs().UriEncode());}')
        script = (f'string i;object o;object l=dom.GetObject({container});'
                  'if(l){foreach(i,l.EnumIDs()){o=dom.GetObject(i.ToInteger());'
                  f'if(o){{Write(i#"\\t");{members}Write("\\n");}}}}}}')
        try:
            rows = self._records(script)
        except ConnectionFailed as err:
            raise CcuError("Diese Kategorie gibt es auf der CCU nicht.") from err
        children = {row[0]: valid_ids(row[1]) for row in rows}
        ids = list(children)
        infos = self.describe(ids + [i for sub in children.values() for i in sub])
        return [i for i in ids if i in infos], children if with_members else {}, infos

    def children(self, parents):
        """Unterobjekte vieler Objekte: {ID: [ObjectInfo, ...]}, parents = [(ID, Typ)]."""
        bodies = {
            "DEVICE": "Write(o.Channels().EnumIDs());",
            "CHANNEL": "Write(o.DPs().EnumIDs());",
            "ENUM": "Write(o.EnumIDs());",
            "FAVORITE": "Write(o.EnumIDs());",
            "PROGRAM": 'r=o.Rule();while(r){Write(r.ID()#"\\t");r=r.RuleSubRule();}',
            "RULE": 'Write(o.RuleConditions()#"\\t");r=o.RuleDestination();if(r){Write(r.ID());}',
            "CONDITION": "Write(o.CndSingleConditions());",
            "DESTINATION": "Write(o.DestSingleDestinations());",
        }
        parts = [f'o=dom.GetObject({check_id(oid)});if(o){{Write("{oid}|");{bodies[otype]}Write("\\n");}}'
                 for oid, otype in dict.fromkeys(parents) if otype in bodies]
        lines = self.run("object o;object r;" + "".join(parts)).split("\n")
        members = {oid: valid_ids(ids) for oid, found, ids in (line.partition("|") for line in lines) if found}
        infos = self.describe([i for ids in members.values() for i in ids])
        return {oid: [infos[i] for i in ids if i in infos] for oid, ids in members.items()}

    def details(self, oid, with_paramsets):
        """Alle Eigenschaften eines Objekts."""
        oid = check_id(oid)
        info = self.describe([oid]).get(oid)
        if not info:
            raise CcuError(f"Es gibt kein Objekt mit der ID {oid}.")
        properties = self._read_properties(oid, info)
        live_ids = [oid] if info.type in catalog.LIVE_TYPES else []
        if info.type in ("DEVICE", "CHANNEL"):
            group = self._datapoints(oid, info.type)
            live_ids = [child.live_id for child in group.children if child.live_id]
            properties.insert(0, group)
        if info.type == "CALENDARDP":
            properties.insert(0, Property("Einstellung", info.hint, hint=info.hint))
        properties += self._metadata(oid)
        if with_paramsets and info.type in catalog.PARAMSET_TYPES:
            properties += self._paramsets(oid)
        return ObjectDetails(info, properties, live_ids)

    def _read_properties(self, oid, info):
        wanted = [(name, kind) for name, kind in
                  catalog.PROPERTIES.get(info.type, catalog.DEFAULT_PROPERTIES)
                  if name in self._known]
        values, failed = {}, set()
        remaining = wanted
        for _ in range(c.MAX_PROPERTY_RETRIES):
            values.update(self._read_values(oid, remaining, info.type))
            # Bricht das Skript ab, war die erste fehlende Eigenschaft schuld
            missing = [entry for entry in remaining if entry[0] not in values]
            if not missing:
                break
            failed.add(missing[0][0])
            remaining = missing[1:]
        wanted = [(name, catalog.REF if values.get(catalog.REF_IF_TYPE.get(name)) in catalog.IVT_IDS
                   else kind) for name, kind in wanted]
        ref_ids = [i for name, kind in wanted if kind for i in valid_ids(values.get(name, ""))]
        targets = self.describe(ref_ids) if ref_ids else {}
        result = []
        for name, kind in wanted:
            if name not in values:
                result.append(Property(name, "", "nicht lesbar" if name in failed else "nicht gelesen"))
                continue
            value, text, refs = values[name], "", []
            if kind:
                refs = [targets[i] for i in valid_ids(value) if i in targets]
                value = ", ".join(valid_ids(value)) or value
                text = refs[0].name if len(refs) == 1 else ("" if refs else "kein Objekt")
            elif name in ("Value", "LastValue", "LastChangeValue"):
                value = clean_value(value, values.get("ValueType", ""))
                text = info.text if name == "Value" else value_text(
                    value, values.get("ValueName0", ""), values.get("ValueName1", ""),
                    values.get("ValueList", ""))
            else:
                if name == "ValueUnit":
                    value = html.unescape(value)
                elif name in ("RightVal1", "RightVal2") and values.get(f"{name}ValType") == catalog.IVT_FLOAT:
                    value = clean_value(value, catalog.IVT_FLOAT)
                text = catalog.explain(name, value, values.get("LeftValType", ""))
                if name == "DestinationValueParam" and values.get(f"{name}Type") == catalog.IVT_DELAY:
                    value, text = catalog.delay(value)
            hint = refs[0].hint if len(refs) == 1 else ""
            if hint:
                text = hint.partition("\n")[0]
            prop = Property(name, value, text, kind, refs, hint=hint)
            if name == "Value" and info.type in catalog.LIVE_TYPES:
                prop.live_id = oid
            result.append(prop)
        return result

    def _read_values(self, oid, wanted, otype):
        parts = []
        for name, kind in wanted:
            read = (f"x=o.{name}();if(x){{Write(x.ID());}}" if kind == catalog.OBJ
                    else f"Write(o.{name}().ToString().UriEncode());")
            if name in catalog.ASKS_DEVICE and otype in catalog.ASKS_DEVICE_TYPES:
                read = f"if({_HAS_VALUE}){{{read}}}"
            parts.append(f'Write("{name}\\t");{read}Write("\\t{END_MARK}\\n");')
        output = self.run(f"object x;object o=dom.GetObject({oid});if(o){{{''.join(parts)}}}")
        values = {}
        for line in output.split("\n"):
            cells = line.split("\t")
            if len(cells) == 3 and cells[2] == END_MARK:
                values[cells[0]] = _decode(cells[1])
        return values

    def _datapoints(self, oid, otype):
        """Datenpunkte eines Kanals oder aller Kanäle eines Geräts mit Wert und Zeit."""
        loop = ('foreach(d,k.DPs().EnumIDs()){p=dom.GetObject(d.ToInteger());'
                'if(p){Write(d#"\\t"#k.ChnNumber()#"\\t");'
                'if(p.TypeName()=="HSSDP"){Write(p.HssType().UriEncode());}Write("\\n");}}')
        if otype == "DEVICE":
            loop = f"foreach(n,o.Channels().EnumIDs()){{k=dom.GetObject(n.ToInteger());if(k){{{loop}}}}}"
        else:
            loop = f"k=o;{loop}"
        rows = self._records("string n;string d;object k;object p;"
                             f"object o=dom.GetObject({oid});if(o){{{loop}}}")
        infos = self.describe([row[0] for row in rows])
        group = Property("Datenpunkte", f"{len(rows)}", group=True)
        for dp_id, number, hss_type in rows:
            dp = infos.get(dp_id)
            if dp:
                group.children.append(Property(
                    f"{number}.{hss_type or dp.name}", with_unit(dp.value, dp.unit),
                    dp.text if dp.no_value else time_and_text(dp.time, dp.text),
                    refs=[dp], live_id=dp_id if dp.type in catalog.LIVE_TYPES else "", time=dp.time))
        return group

    def _metadata(self, oid):
        rows = self._records(
            f"string m;object o=dom.GetObject({oid});if(o){{foreach(m,o.EnumMetaData()){{"
            'Write(m.UriEncode()#"\\t"#o.MetaData(m).ToString().UriEncode()#"\\n");}}')
        if not rows:
            return []
        return [Property("MetaData", f"{len(rows)}", group=True, children=[
            Property(row[0], html.unescape(row[1]) if row[0] == "UNIT" else row[1]) for row in rows])]

    def _paramsets(self, oid):
        rows = self._records(
            f"object o=dom.GetObject({oid});if(o){{object f=dom.GetObject(o.Interface());"
            'if(f){Write(f.Name().UriEncode()#"\\t"#o.Address().UriEncode()#"\\n");}}')
        if not rows or not rows[0][1]:
            return []
        target = {"interface": rows[0][0], "address": rows[0][1]}
        return [self._device_description(target), self._master(target)]

    def _device_description(self, target):
        group = Property("Gerätebeschreibung", "", group=True)
        try:
            data = self.api.call("Interface.getDeviceDescription", **target)
        except ConnectionFailed:
            raise
        except CcuError as err:
            group.text = str(err)
            return group
        if isinstance(data, dict):
            group.children = [Property(key, _json_text(value)) for key, value in data.items()]
        return group

    def _master(self, target):
        group = Property("Paramset MASTER", "", group=True)
        target = {**target, "paramsetKey": "MASTER"}
        try:
            values = self.api.call("Interface.getParamset", **target)
            described = self.api.call("Interface.getParamsetDescription", **target)
        except ConnectionFailed:
            raise
        except CcuError as err:
            group.text = str(err)
            return group
        if not isinstance(values, dict) or not values:
            group.text = "keine Einträge"
            return group
        info = {entry.get("NAME"): entry for entry in described or [] if isinstance(entry, dict)}
        for key, value in values.items():
            entry = info.get(key, {})
            parts = [f"{label} {_json_text(entry[name])}" for label, name in
                     (("min", "MIN"), ("max", "MAX"), ("Standard", "DEFAULT"))
                     if entry.get(name) not in (None, "")]
            unit = html.unescape(str(entry.get("UNIT") or ""))
            group.children.append(Property(key, f"{_json_text(value)} {unit}".strip(), ", ".join(parts)))
        group.value = f"{len(values)}"
        return group

    # --- Schreiben ------------------------------------------------------------

    def write(self, oid, otype, name, text):
        """Schreibt eine Eigenschaft. Der Wert kommt als Text aus der Eingabe."""
        oid = check_id(oid)
        kind = catalog.WRITABLE.get(otype, {}).get(name)
        if not kind:
            raise CcuError(f"{name} ist nicht schreibbar.")
        if kind == "value":
            value_type = self.run(f"Write(dom.GetObject({oid}).ValueType());").strip()
            kind = {catalog.IVT_BINARY: "bool", catalog.IVT_FLOAT: "real",
                    catalog.IVT_INTEGER: "integer"}.get(value_type, "string")
        method = catalog.WRITE_METHOD.get(name, name)
        literal = _literal(kind, text)
        answer = self.run(f'object o=dom.GetObject({oid});if(o){{if(o.TypeName()=="{otype}")'
                          f'{{Write(o.{method}({literal}));Write("\\t{END_MARK}");}}}}')
        if not answer.endswith("\t" + END_MARK):
            raise CcuError("Schreiben fehlgeschlagen, das Objekt gibt es so nicht mehr.")
        if answer.startswith("false"):
            raise CcuError("Die ReGa hat den Wert abgelehnt.")

    # --- Abo --------------------------------------------------------------------

    def subscribe(self):
        """Meldet einen Client an und liefert seine ID."""
        client = self.run("integer n=dom.ClientRegisterPolling();if(n>0){"
                          f"dom.ClientMaxResponseTime(n,{c.POLL_MAX_WAIT_MS});"
                          f"dom.ClientMinResponseTime(n,{c.POLL_MIN_WAIT_MS});}}Write(n);").strip()
        if not _ID_RE.match(client) or client == "0":
            raise CcuError("Alle Abo-Clients der ReGa (16) sind belegt.")
        return client

    def add_ids(self, client, ids):
        self._change_ids("ClientAddObjectIDs", client, ids)

    def remove_ids(self, client, ids):
        self._change_ids("ClientRemoveObjectIDs", client, ids)

    def _change_ids(self, method, client, ids):
        ids = [check_id(i) for i in ids]
        for start in range(0, len(ids), c.SUBSCRIBE_CHUNK):
            joined = ",".join(ids[start:start + c.SUBSCRIBE_CHUNK])
            self.run(f'dom.{method}({check_id(client)},"{joined}");')

    def poll(self, client):
        """Wartet auf Änderungen: (Liste von Change, Zahl der verlorenen)."""
        answer = self.run(f"Write(dom.ClientPollData({check_id(client)}));", c.POLL_HTTP_TIMEOUT_S)
        error = re.search(r"<error>(.*?)</error>", answer)
        if error:
            raise UnknownClient(error.group(1))
        if "<polldata>" not in answer:
            raise ConnectionFailed("Unvollständige Antwort auf die Abo-Abfrage")
        lost = re.search(r"<lost>(\d+)</lost>", answer)
        changes = []
        for block in _OBJ_RE.findall(answer):
            oid, vtype = _tag(block, "dpid"), _tag(block, "valtype")
            if _ID_RE.match(oid):
                changes.append(Change(oid, _tag(block, "ts"),
                                      clean_value(_redecode(_tag(block, "value")), vtype)))
        return changes, int(lost.group(1)) if lost else 0

    def unsubscribe(self, client):
        self.run(f"dom.ClientUnregisterPolling({check_id(client)});")


def _tag(block, name):
    match = re.search(rf"<{name}>(.*?)</{name}>", block, re.S)
    text = match.group(1) if match else ""
    for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        text = text.replace(entity, char)
    return text


def _json_text(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ", ".join(_json_text(v) for v in value)
    return str(value)


def _literal(kind, text):
    if kind == "bool":
        if text not in ("true", "false"):
            raise CcuError("Erlaubt sind nur true und false.")
        return text
    if kind == "integer":
        if not re.match(r"^-?\d{1,10}$", text.strip()):
            raise CcuError("Bitte eine ganze Zahl eingeben.")
        return f'"{text.strip()}".ToInteger()'
    if kind == "real":
        number = text.strip().replace(",", ".")
        if not re.match(r"^-?\d{1,15}(\.\d{1,10})?$", number):
            raise CcuError("Bitte eine Zahl eingeben.")
        return f'"{number}".ToFloat()'
    return quote(text)
