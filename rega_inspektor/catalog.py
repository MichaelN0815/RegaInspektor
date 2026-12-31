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
    ("DPUsageCount", PLAIN), ("DPEnumUsagePrograms", REFS)] + _plain(
    "TimestampSeconds LastTimestampSeconds LastChangeTimestampSeconds "
    "ValueChangeTimestampSeconds EventTimestampSeconds LastTriggerTimeSeconds")
_DP = _DP_HEAD + _COMMON + _DP_TAIL

PROPERTIES = {
    "DEVICE": _COMMON + _plain("Address HssType Label") + [
        ("Interface", REF), ("Channels", REFS)] + _plain(
        "CreatingCompleted ReadyConfig LastTestCompletedTime "
        "LastTestCompletedTimeSeconds"),
    "CHANNEL": _plain("LastTimestamp LastDPActionTime") + _COMMON + _plain(
        "Address HssType HssParentType Label ChnLabel ChannelType "
        "ChnNumber ChnDirection") + [
        ("Device", REF), ("Interface", REF), ("ChnRoom", REFS), ("ChnFunction", REFS),
        ("DPs", REFS), ("DefaultDPWrite", REF), ("ChnGroupPartnerId", REF),
        ("ChnEnumDPUsagePrograms", REFS)] + _plain(
        "ChnDPUsageCount ChnLinkCount ChnArchive ChnAESActive ChnAESOperation "
        "ReadyConfig LastTimestampSeconds LastDPActionTimeSeconds"),
    "HSSDP": _DP + _plain("HSSID HssType HSSAddress EnumSpecialIDs"),
    "VARDP": _DP,
    "ALARMDP": _plain("Value Timestamp AlState AlOccurrenceTime AlCounter")
        + _DP_HEAD[2:] + _COMMON + _DP_TAIL + _plain("AlType AlExpression") + [
        ("AlTriggerDP", REF), ("AlDestMapDP", REF),
        ("AlCondition", OBJ)] + _plain(
        "AlOccurrenceTimeSeconds"),
    "CALENDARDP": _DP + _plain(
        "TimerType Time Begin End Period Weekdays SunOffsetType CalDuration "
        "CalRepeatTime CalRepetitionCount CalRepetitionValue CalStartOffset CalEndOffset "
        "CalRandomOffset CalStartEarliest CalStartLatest CalEndEarliest CalEndLatest "
        "CalEndAtSunrise Next"),
    "MAPDP": _DP + _plain("BreakOnRestart Expression") + [
        ("Condition", OBJ)],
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
    "SINGLECONDITION": _COMMON + _plain("ConditionType ConditionType2 OperatorType "
        "NegateCondition LeftValType") + [
        ("LeftVal", PLAIN)] + _plain(
        "RightVal1ValType RightVal1 RightVal2ValType RightVal2") + [
        ("ConditionChannel", REF), ("ConditionParent", REF)],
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
    "ValueType": _ivt, "LeftValType": _ivt, "RightVal1ValType": _ivt, "RightVal2ValType": _ivt,
    "DestinationParam": _ivt, "DestinationValueType": _ivt, "DestinationValueParamType": _ivt,
    "ValueSubType": _ist,
    "CndOperatorType": _operator, "OperatorType": _operator, "RuleOperatorType": _operator,
    "ConditionType2": {"4": "bei Änderung auslösen", "13": "bei Aktualisierung auslösen",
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


def explain(name, value):
    """Klartext zu einem Zahlencode, sonst leer."""
    if name == "Operations" and value.isdigit():
        return ", ".join(text for bit, text in OPERATION_NAMES if int(value) & bit)
    if is_never(value):
        return "nie / unbekannt"
    return VALUE_TEXTS.get(name, {}).get(value, "")


def all_methods():
    """Alle im Katalog benutzten Methoden, sortiert."""
    lists = list(PROPERTIES.values()) + [DEFAULT_PROPERTIES]
    return sorted({name for props in lists for name, _ in props})
