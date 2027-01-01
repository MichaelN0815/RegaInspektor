"""Alle Einstellwerte des Programms an einer Stelle."""

APP_NAME = "RegaInspektor"
APP_TITLE = "Rega-Inspektor"
REPO_URL = "https://github.com/MichaelN0815/RegaInspektor"
ICON_FILE = "icon.ico"          # Vorlage: icon.svg

# --- Verbindung ---------------------------------------------------------------
JSON_API_PATH = "/api/homematic.cgi"
HTTP_PORT = 80
HTTPS_PORT = 443
HTTP_TIMEOUT_S = 30
CONNECT_TIMEOUT_S = 3           # nur der Verbindungsaufbau, fällt bei ausgeschalteter CCU auf
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
SESSION_RENEW_S = 60            # ReGa beendet Sitzungen nach 300 s ohne Zugriff
RPC_ERROR_ACCESS = 400          # Sitzung abgelaufen oder zu wenig Rechte
RPC_ERROR_LOGIN = 501

# --- Suche im Netz --------------------------------------------------------------
SSDP_ADDRESS = "239.255.255.250"
SSDP_PORT = 1900
UPNP_PATH = "/upnp/basic_dev.cgi"
DISCOVERY_WAIT_S = 6            # die CCU arbeitet Anfragen einzeln ab, auch die anderer Geräte
DISCOVERY_SEND_S = (0, 1.5, 3)  # UDP kann verloren gehen, daher mehrfach fragen
DISCOVERY_HTTP_TIMEOUT_S = 3
DISCOVERY_MAX_BYTES = 64 * 1024
DISCOVERY_MAX_NAME = 64

# --- Abfragen -----------------------------------------------------------------
DESCRIBE_CHUNK = 300            # Objekte je Skript, damit ReGa nicht lange blockiert
CHILDREN_CHUNK = 40             # Zweige je Skript beim Nachladen für die Suche
MAX_PROPERTY_RETRIES = 15       # Eigenschaften, an denen ein Objekt scheitern darf
SELECTION_DELAY_MS = 200
SCRIPT_TIMEOUT_S = 120          # Skripte aus dem Fenster "Skript testen"
SCRIPT_FILE_MAX = 512 * 1024    # Byte beim Import
SCRIPT_SUFFIX = "hm"
SCRIPT_NAME = "skript"          # Dateiname beim Export, solange keiner bekannt ist
LOG_FILES = ("/var/log/messages", "/var/log/hmserver.log")     # feste Pfade, gehen in einen Befehl
LOG_TAIL_BYTES = 256 * 1024     # so viel vom Ende jeder Datei, sonst dauert es auf der CCU zu lang
INVALID_IDS = ("", "0", "65535", "4294967295", "null")

# --- Abo (dom.Client...() von ReGaHss) ----------------------------------------
LIVE_MIN_BUILD = 278            # R1.00.0388.0278: Zeitstempel, <lost>, <error>
POLL_MAX_WAIT_MS = 10000        # ReGa verwirft den Client nach dem Doppelten
POLL_MIN_WAIT_MS = 200          # Änderungen kurz sammeln
POLL_HTTP_TIMEOUT_S = POLL_MAX_WAIT_MS / 1000 + 10
RECONNECT_DELAYS_S = (2, 5, 10, 30)
LIVE_REREAD_MS = 1000           # übrige Eigenschaften nach einer Meldung neu lesen
WAKE_INTERVAL_S = 0.1           # so schnell wirkt eine neue Auswahl
SUBSCRIBE_CHUNK = 500           # IDs je ClientAddObjectIDs()
SHUTDOWN_WAIT_S = POLL_HTTP_TIMEOUT_S + 5

# --- Gespeicherte Historie ------------------------------------------------------
HISTORY_FILE = "historie.sqlite"
HISTORY_KEEP_DAYS = 90
HISTORY_PRUNE_MS = 24 * 60 * 60 * 1000
HISTORY_LOCK_TIMEOUT_S = 2      # falls das Programm zweimal läuft

# --- Oberfläche ---------------------------------------------------------------
HISTORY_MAX_ROWS = 20000        # in der Anzeige, die Datei darf mehr enthalten
CELL_PREVIEW_CHARS = 200
MAX_COLUMNS = 6                 # breiteste Liste, für Tooltips über die ganze Zeile
DEFAULT_SIZE = (1300, 800)
DEFAULT_SPLIT_MAIN = (560, 740)
DEFAULT_SPLIT_RIGHT = (520, 260)
SCRIPT_SIZE = (950, 650)
SCRIPT_SPLIT = (380, 270)       # Skript, darunter Ausgabe und Variablen
SCRIPT_SPLIT_RESULT = (520, 430)
LOG_SIZE = (1100, 650)
LOG_SPLIT = (480, 130)          # Liste, darunter die gewählte Meldung
LOG_COLUMNS = (150, 110, 70)    # Zeit, Quelle, Stufe
TAB_CHARS = 4
FONT_SIZES = (7, 20)            # Punkt, kleinste und größte einstellbare Schrift
ROW_PERCENTS = (100, 200)       # Zeilenhöhe, 100 = so hoch wie die Schrift es braucht
ROW_PERCENT_STEP = 10
TABLE_ROW_PADDING = 6
STATUS_MESSAGE_MS = 8000
DARK_LIGHTNESS = 128            # dunkleres Fenster: das System steht auf dunklem Design
COLORS_LIGHT = {"button": "#e1e1e1", "button_hover": "#e5f1fb", "button_down": "#cce4f7",
                "button_border": "#adadad", "button_off": "#efefef",
                "hover": "#eaf4fe", "row": "#d3e8fc", "cell": "#a8d0f5",
                "accent": "#1f6fb5", "header": "#1f5f99", "header_text": "#ffffff",
                "error": "#ffc4c4", "inactive": "#808080"}
COLORS_DARK = {"button": "#46515e", "button_hover": "#53667a", "button_down": "#3a4754",
               "button_border": "#75879a", "button_off": "#33393f",
               "hover": "#2c3947", "row": "#2f4a64", "cell": "#3c6a94",
               "accent": "#6cb2ee", "header": "#1d4469", "header_text": "#ffffff",
               "error": "#7a3030", "inactive": "#8a9097"}
SCHEMES = (("system", "wie System"), ("light", "hell"), ("dark", "dunkel"))
# Grundfarben, wenn das Design fest gewählt ist. Sonst kommen sie vom System.
PALETTE_LIGHT = {"button": "#f0f0f0", "window": "#f0f0f0", "base": "#ffffff", "alternate": "#f6f6f6",
                 "text": "#000000", "disabled": "#8c8c8c", "hint": "#757575", "link": "#1f6fb5",
                 "tooltip": "#ffffe1"}
PALETTE_DARK = {"button": "#3a3f45", "window": "#26292d", "base": "#1c1e21", "alternate": "#23262a",
                "text": "#e8e8e8", "disabled": "#80868c", "hint": "#969ca3", "link": "#6cb2ee",
                "tooltip": "#33383e"}
LABEL_GAP = 16
COLUMN_WIDTHS = (1, 5000)       # gültige Spaltenbreiten beim Laden der Einstellungen
TITLE_MIN_WIDTH = 120           # Name über den Eigenschaften, darunter wird er abgeschnitten
LANGUAGE_FILE = "qtbase_de"     # Texte von Qt selbst: Abbrechen, Ja, Nein, Kopieren ...
SEARCH_OR = "|"                 # trennt mehrere Suchbegriffe, einer davon muss passen
SEARCH_DELAY_MS = 300           # erst suchen, wenn das Tippen kurz ruht
