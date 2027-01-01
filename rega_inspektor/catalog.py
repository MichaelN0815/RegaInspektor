"""Katalog der lesbaren Eigenschaften je Objekttyp.

ReGa kann nicht sagen, welche Methoden ein Objekt hat. Deshalb steht hier eine
Liste je Typ. Sie enthält nur Methoden, die in den öffentlichen Quellen von
OpenCCU-Base oder in der Objektanzeige des SDV vorkommen. Welche davon an welchem
Typ etwas liefern und nichts verändern, wurde an ReGaHss R1.00.0388.0292 ausprobiert.

Bewusst nicht enthalten:
- Channel.State() und DP.State() zum Lesen: beide fragen den
  Schnittstellenprozess (getValue). Value() liefert den Stand in der ReGa.
- UserPwd(): Kennwörter gehören nicht in eine Anzeige.
"""

# Art einer Eigenschaft
PLAIN = ""        # Text, Zahl, Zeit
REF = "ref"       # ID eines Objekts
REFS = "refs"     # Liste von IDs
OBJ = "obj"       # Methode liefert ein Objekt, gezeigt wird seine ID


def _plain(names):
    return [(name, PLAIN) for name in names.split()]


_COMMON = _plain("Name ID TypeName Type Enabled Used Internal Visible Unerasable")

_DP_HEAD = _plain(
    "Value Timestamp ValueName ValueUnit LastValue LastTimestamp LastChangeValue "
    "LastChangeTimestamp ValueChangeTimestamp EventTimestamp")
_DP_TAIL = _plain(
    "ValueType ValueTypeStr ValueSubType ValueList ValueMin ValueMax ValueName0 "
    "ValueName1 Operations DPInfo DPArchive LastTriggerTime") + [
    ("LastTriggerID", REF), ("Channel", REF),
    ("DPUsageCount", PLAIN), ("DPEnumUsagePrograms", REFS)]
_DP_SECONDS = _plain(
    "TimestampSeconds LastTimestampSeconds LastChangeTimestampSeconds "
    "ValueChangeTimestampSeconds EventTimestampSeconds LastTriggerTimeSeconds")


def _dp(special=(), head=_DP_HEAD):
    """Zustand, Allgemeines, Besonderes des Typs, Beschreibung und zuletzt die Zeitstempel als Zahl."""
    return head + _COMMON + list(special) + _DP_TAIL + _DP_SECONDS


PROPERTIES = {
    "DEVICE": _COMMON + _plain("Address HssType Label") + [
        ("Interface", REF), ("Channels", REFS)] + _plain(
        "CreatingCompleted ReadyConfig LastTestCompletedTime "
        "LastTestCompletedTimeSeconds"),
    "CHANNEL": _plain("LastDPActionTime") + _COMMON + _plain(
        "Address HssType HssParentType Label ChnLabel ChannelType "
        "ChnNumber ChnDirection") + [
        ("Device", REF), ("Interface", REF), ("ChnRoom", REFS), ("ChnFunction", REFS),
        ("DPs", REFS), ("DefaultDPWrite", REF), ("ChnGroupPartnerId", REF),
        ("ChnEnumDPUsagePrograms", REFS)] + _plain(
        "ChnDPUsageCount ChnLinkCount ChnArchive ChnAESActive ChnAESOperation "
        "ReadyConfig LastDPActionTimeSeconds"),
    "HSSDP": _dp(_plain("HSSID HssType HSSAddress EnumSpecialIDs")),
    "VARDP": _dp(),
    "ALARMDP": _dp(_plain("AlType AlExpression") + [
        ("AlTriggerDP", REF), ("AlDestMapDP", REF), ("AlCondition", OBJ)],
        _plain("Value Timestamp AlState AlOccurrenceTime AlCounter") + _DP_HEAD[2:])
        + _plain("AlOccurrenceTimeSeconds"),
    "CALENDARDP": _dp(_plain(
        "TimerType Time Begin End Period Weekdays SunOffsetType CalDuration "
        "CalRepeatTime CalRepetitionCount CalRepetitionValue CalStartOffset CalEndOffset "
        "CalRandomOffset CalStartEarliest CalStartLatest CalEndEarliest CalEndLatest "
        "CalEndAtSunrise Next")),
    "MAPDP": _dp(_plain("BreakOnRestart Expression") + [("Condition", OBJ)]),
    "PROGRAM": _plain("Active ProgramLastExecuteTime") + _COMMON + _plain(
        "PrgInfo ExecuteOnStartup BreakOnRestart") + [
        ("DayTypeProgId", REF), ("ProgramCopyID", REF), ("Rule", OBJ),
        ("MainCondition", OBJ), ("ActiveDP", OBJ), ("MapDP", OBJ),
        ("ProgramLastExecuteTimeSeconds", PLAIN)],
    "RULE": _COMMON + _plain("ElseIfFlag RuleOperatorType") + [
        ("RuleConditions", REFS), ("RuleDestination", OBJ), ("RuleSubRule", OBJ),
        ("RuleParentID", REF), ("RuleProgramID", REF)],
    "CONDITION": _COMMON + _plain("CndOperatorType CndSingleCount") + [
        ("CndSingleConditions", REFS), ("CndParent", REF)],
    # liest sich von oben nach unten wie die Bedingung im Editor
    "SINGLECONDITION": _COMMON + [
        ("ConditionType2", PLAIN), ("ConditionChannel", REF), ("LeftVal", PLAIN)] + _plain(
        "LeftValType NegateCondition ConditionType RightVal1 RightVal1ValType RightVal2 RightVal2ValType "
        "OperatorType") + [("ConditionParent", REF)],
    "DESTINATION": _COMMON + _plain("BreakOnRestart DestSingleCount") + [
        ("DestSingleDestinations", REFS), ("DstParent", REF)],
    "SINGLEDESTINATION": _COMMON + _plain("DestinationParam DestinationValueType "
        "DestinationValue DestinationValueParamType DestinationValueParam") + [
        ("DestinationDP", REF), ("DestinationChannel", REF),
        ("DestinationParent", REF), ("DestinationProgram", REF)],
    "ENUM": _COMMON + _plain("EnumType EnumTypeName EnumInfo Count") + [
        ("EnumIDs", REFS)],
    "FAVORITE": _COMMON + _plain("EnumType EnumTypeName EnumInfo Count") + [
        ("EnumIDs", REFS)],
    "INTERFACE": _COMMON + _plain("InterfaceUrl"),
    "USER": _COMMON + _plain("UserLevel UserFirstName UserLastName "
        "UserMailAddress UserPhoneNumber UserShowLogin UserClient "
        "UserEasyLinkMode") + [("UserFavorite", REF)],
}
DEFAULT_PROPERTIES = _COMMON

LIVE_TYPES = ("HSSDP", "VARDP", "ALARMDP")      # Objekte, die sich abonnieren lassen
VALUE_TYPES = LIVE_TYPES + ("CALENDARDP", "MAPDP")

# Hat ein Gerätedatenpunkt seit dem Start der ReGa noch keinen Wert, fragen diese Methoden die Schnittstelle.
# Das ändert den Zeitstempel, und kennt auch sie keinen Wert, gibt es Fehler im Log der CCU.
ASKS_DEVICE_TYPES = ("HSSDP",)
ASKS_DEVICE = ("Value", "ValueName")
NO_VALUE = "noch kein Wert"

PARAMSET_TYPES = ("DEVICE", "CHANNEL")

# Typen, die in der Liste links einen Zweig haben
BRANCH_TYPES = ("DEVICE", "CHANNEL", "ENUM", "FAVORITE", "PROGRAM", "RULE", "CONDITION",
                "DESTINATION")

DISPLAY_NAMES = {"Value": "State / Value"}

# Auswahl "Typ": Anzeige, ReGa-Konstante, Mitglieder gleich mitladen
PINNED = "PINNED"
CATEGORIES = (
    ("Geräte", "ID_DEVICES", True),
    ("Räume", "ID_ROOMS", True),
    ("Gewerke", "ID_FUNCTIONS", True),
    ("Systemvariablen", "ID_SYSTEM_VARIABLES", False),
    ("Programme", "ID_PROGRAMS", False),
    ("Gruppen (Programme/SV)", "ID_GROUPINGS", True),
    ("Favoriten", "ID_FAVORITES", True),
    ("Servicemeldungen", "ID_SERVICES", False),
    ("Schnittstellen", "ID_INTERFACES", False),
    ("Benutzer", "ID_USERS", False),
    ("Beobachtete Objekte", PINNED, False),
)

# Schreibbare Eigenschaften: Name -> Wertart. "value" = Art aus ValueType.
_W_COMMON = {"Name": "string", "Enabled": "bool", "Internal": "bool",
             "Visible": "bool", "Unerasable": "bool"}
_W_DP = {"Value": "value", "DPInfo": "string", "DPArchive": "bool"}
_W_VAR = {"ValueUnit": "string", "ValueList": "string", "ValueMin": "value",
          "ValueMax": "value", "ValueName0": "string", "ValueName1": "string"}
WRITABLE = {
    "DEVICE": _W_COMMON,
    "CHANNEL": {**_W_COMMON, "ChnArchive": "bool"},
    "HSSDP": {**_W_COMMON, **_W_DP},
    "VARDP": {**_W_COMMON, **_W_DP, **_W_VAR},
    "ALARMDP": {**_W_COMMON, **_W_DP},
    "PROGRAM": {**_W_COMMON, "PrgInfo": "string", "Active": "bool",
                "ExecuteOnStartup": "bool"},
    "ENUM": {**_W_COMMON, "EnumInfo": "string"},
}
# Geschrieben wird der Wert über State(), das bei Geräten auch sendet
WRITE_METHOD = {"Value": "State"}

MULTILINE = ("Value", "DPInfo", "PrgInfo", "EnumInfo")

OPERATION_WRITE = 2
IVT_BINARY, IVT_FLOAT, IVT_INTEGER = "2", "4", "16"
IVT_STRING = "20"
IVT_CURRENT_DATE = "24"         # Bedingung mit Zeitmodul
IVT_DELAY = "28"                # Aktivität mit Verzögerung
IST_ENUM = "29"
IVT_IDS = ("18", "19")          # ivtObjectId, ivtSystemId

# Steht hier nur dann eine Objekt-ID, wenn die zweite Eigenschaft das sagt
REF_IF_TYPE = {"LeftVal": "LeftValType", "RightVal1": "RightVal1ValType",
               "RightVal2": "RightVal2ValType", "DestinationValue": "DestinationValueType"}

_IVT = dict(enumerate(
    "Empty Null Binary Toggle Float RelScaling Scaling BitMask Byte Word Date Time DateTime "
    "? ? ? Integer DWord ObjectId SystemId String SceneNumber CurrentValue CurrentDateTime "
    "CurrentDate CurrentTime Sunrise Sunset Delay CalMonthly CalYearly CalOnce CalDaily "
    "CalWeekly DeviceId SpecialValue".split()))
_IST = dict(enumerate(
    "Generic Switch Bool Enable Step UpDown Alarm OpenClose State ByteCounter CharAscii "
    "Char8859 WordCounter DWordCounter Temperature Velocity Lux Degree ValueS ValueU SMS "
    "EMail StopStart Present ByteUCounter IntUCounter Percent Humidity Action Enum".split()))
_ivt = {str(k): "ivt" + v for k, v in _IVT.items() if v != "?"}
_ist = {str(k): "ist" + v for k, v in _IST.items()}
_operator = {"0": "OPERATOR_NONE", "1": "OPERATOR_AND", "2": "OPERATOR_OR", "3": "OPERATOR_XOR"}

VALUE_TEXTS = {
    "ValueType": _ivt, "RightVal1ValType": _ivt, "RightVal2ValType": _ivt,
    "LeftValType": {**_ivt, "0": "leer (ivtEmpty)", "18": "ID eines Datenpunkts (ivtObjectId)",
                    "19": "ID einer Systemvariable (ivtSystemId)",
                    "24": "Zeitmodul steht in RightVal1 (ivtCurrentDate)"},
    "DestinationParam": {**_ivt, "0": "leer (ivtEmpty), es passiert nichts", "18": "Geräteauswahl (ivtObjectId)",
                         "19": "Systemvariable (ivtSystemId)", "20": "Skript (ivtString)"},
    "DestinationValueType": _ivt, "DestinationValueParamType": {**_ivt, "0": "sofort (ivtEmpty)", "28": "verzögert um (ivtDelay)"},
    "ValueSubType": _ist,
    "CndOperatorType": _operator, "OperatorType": _operator, "RuleOperatorType": _operator,
    "NegateCondition": {"true": "NICHT Bei", "false": "Bei"},
    "ConditionType": {
        **dict.fromkeys(("2", "4", "7", "13", "14", "15"), "Bedeutung undokumentiert"),
        "1": "gleich RightVal1 (Auswahl, Text, Taste)", "3": "Zeitsteuerung",
        "5": "gleich RightVal1 (Zahl)", "6": "ab RightVal1 bis unter RightVal2",
        "8": "größer als RightVal1", "9": "größer oder gleich RightVal1",
        "10": "kleiner als RightVal1", "11": "kleiner oder gleich RightVal1",
        "12": "ungleich RightVal1", "16": "bei jedem Wert"},
    "ConditionType2": {"1": "Grundeinstellung (Tasten)", "4": "bei Änderung auslösen", "13": "bei Aktualisierung auslösen",
                       "15": "nur prüfen"},
    "AlState": {"0": "asNone", "1": "asOncoming", "2": "asReceipted"},
    "AlType": {str(i): "at" + n for i, n in enumerate(
        "Generic Emergency Fire Burglary System Service".split())},
    "UserLevel": {"0": "iulNone", "1": "iulGuest", "2": "iulUser", "4": "iulMainuser",
                  "8": "iulAdmin"},
    "TimerType": {str(i + 1): "tt" + n for i, n in enumerate(
        "Once Daily Weekdays Periodic CalWeekly CalMonthly CalYearly CalOnce CalDaily".split())},
    "SunOffsetType": {str(i): "sot" + n for i, n in enumerate(
        "None Sunrise BeforeSunrise AfterSunrise Sunset BeforeSunset AfterSunset".split())},
}
# Bei Zeitmodulen heißt derselbe Auslöser in der WebUI anders
TIME_MODULE_TEXTS = {"ConditionType2": {"13": "zu Zeitpunkten auslösen"}}
OPERATION_NAMES = ((1, "lesen"), (2, "schreiben"), (4, "Ereignis"))


def value_kind(otype, value_type, sub_type):
    """Typ einer Systemvariablen, leer bei anderen Objekten."""
    if otype == "ALARMDP":
        return "Alarm"
    if otype != "VARDP":
        return ""
    if value_type == IVT_INTEGER and sub_type == IST_ENUM:
        return "Werte"
    return {IVT_BINARY: "Logik", IVT_FLOAT: "Zahl", IVT_INTEGER: "Zahl", IVT_STRING: "Text"}.get(value_type, "")


def is_never(time):
    """Zeitstempel 0, je nach Zeitzone der CCU 00:00 oder 01:00 Uhr."""
    return time.startswith("1970-01-01")


def delay(time):
    """Verzögerung einer Aktivität: (HH:MM:SS, Klartext).

    Die ReGa speichert sie als Uhrzeit und ergänzt beim Lesen das heutige Datum.
    """
    clock = time.rpartition(" ")[2]
    parts = clock.split(":")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return time, ""
    words = (("Stunde", "Stunden"), ("Minute", "Minuten"), ("Sekunde", "Sekunden"))
    text = " ".join(f"{number} {one if number == 1 else many}"
                    for number, (one, many) in zip(map(int, parts), words) if number)
    return clock, text or "0 Sekunden"


def explain(name, value, left_type=""):
    """Klartext zu einem Zahlencode, sonst leer. left_type: LeftValType der Bedingung."""
    if left_type == IVT_CURRENT_DATE and value in TIME_MODULE_TEXTS.get(name, {}):
        return TIME_MODULE_TEXTS[name][value]
    if name == "Operations" and value.isdigit():
        return ", ".join(text for bit, text in OPERATION_NAMES if int(value) & bit)
    if is_never(value):
        return "nie / unbekannt"
    return VALUE_TEXTS.get(name, {}).get(value, "")


def all_methods():
    """Alle im Katalog benutzten Methoden, sortiert."""
    lists = list(PROPERTIES.values()) + [DEFAULT_PROPERTIES]
    return sorted({name for props in lists for name, _ in props})
