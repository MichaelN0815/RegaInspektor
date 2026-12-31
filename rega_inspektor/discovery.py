"""CCUs im eigenen Netz finden.

Die CCU meldet sich per SSDP (UPnP), das nutzt auch der NetFinder von eQ-3. Der
Rundruf geht über jede Netzwerkkarte einzeln, sonst nähme das System nur eine und
das könnte gerade die einer virtuellen Maschine sein.
"""

import html
import http.client
import re
import select
import socket
import time

from PyQt6.QtNetwork import QAbstractSocket, QNetworkInterface

from . import constants as c

_REQUEST = ("M-SEARCH * HTTP/1.1\r\n"
            f"HOST: {c.SSDP_ADDRESS}:{c.SSDP_PORT}\r\n"
            'MAN: "ssdp:discover"\r\nMX: 1\r\nST: upnp:rootdevice\r\n\r\n').encode("ascii")
_CCU_ID = b"uuid:upnp-BasicDevice-1_0-"       # so weist sich nur eine CCU aus
_NAME_RE = re.compile(r"<friendlyName>(.*?)</friendlyName>", re.S)


def local_addresses():
    """IPv4-Adressen aller aktiven Netzwerkkarten."""
    flags = QNetworkInterface.InterfaceFlag
    return [entry.ip().toString() for card in QNetworkInterface.allInterfaces()
            if card.flags() & flags.IsUp and not card.flags() & flags.IsLoopBack
            for entry in card.addressEntries()
            if entry.ip().protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol]


def _open_sockets():
    sockets = []
    for address in local_addresses():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind((address, 0))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
            sockets.append(sock)
        except OSError:                     # Karte ohne Verbindung
            sock.close()
    return sockets


def _ask(sockets):
    for sock in sockets:
        try:
            sock.sendto(_REQUEST, (c.SSDP_ADDRESS, c.SSDP_PORT))
        except OSError:                     # Karte ohne Verbindung
            pass


def _system_name(address):
    """Name aus der Gerätebeschreibung ("OpenCCU - <Systemname>"), sonst leer."""
    conn = http.client.HTTPConnection(address, c.HTTP_PORT, timeout=c.DISCOVERY_HTTP_TIMEOUT_S)
    try:
        conn.request("GET", c.UPNP_PATH)
        text = conn.getresponse().read(c.DISCOVERY_MAX_BYTES).decode("utf-8", "replace")
    except (OSError, http.client.HTTPException):
        return ""
    finally:
        conn.close()
    match = _NAME_RE.search(text)
    if not match:
        return ""
    name = html.unescape(match.group(1)).strip()
    return (name.partition(" - ")[2] or name)[:c.DISCOVERY_MAX_NAME]


def find_ccus():
    """Dauert DISCOVERY_WAIT_S. Ergebnis: [(IP-Adresse, Systemname)]."""
    sockets = _open_sockets()
    found = set()
    try:
        start = time.monotonic()
        send_at = [start + delay for delay in c.DISCOVERY_SEND_S]
        deadline = start + c.DISCOVERY_WAIT_S
        while sockets and (now := time.monotonic()) < deadline:
            if send_at and now >= send_at[0]:
                send_at.pop(0)
                _ask(sockets)
            left = max(0, (send_at + [deadline])[0] - time.monotonic())
            for sock in select.select(sockets, [], [], left)[0]:
                try:
                    data, sender = sock.recvfrom(4096)
                except OSError:
                    continue
                if _CCU_ID in data:
                    # nur der Absender zählt, die Adresse im Text könnte jeder fälschen
                    found.add(sender[0])
    finally:
        for sock in sockets:
            sock.close()
    return [(address, _system_name(address))
            for address in sorted(found, key=socket.inet_aton)]
