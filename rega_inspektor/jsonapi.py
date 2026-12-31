"""Zugriff auf die JSON-API der CCU, nur mit der Standardbibliothek."""

import hashlib
import http.client
import json
import re
import ssl
import threading

from . import constants as c

_HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.\-]{0,252}[A-Za-z0-9])?$")


class CcuError(Exception):
    """Fehler, dessen Text direkt angezeigt werden kann."""


class ConnectionFailed(CcuError):
    """CCU nicht erreichbar oder Antwort unbrauchbar, ein neuer Versuch lohnt."""


class LoginFailed(CcuError):
    """Anmeldung abgelehnt, nicht automatisch wiederholen."""


class CertificateChanged(CcuError):
    """Zertifikat ist unbekannt oder ein anderes als beim letzten Mal."""

    def __init__(self, fingerprint, known):
        text = ("Das Zertifikat der CCU hat sich geändert." if known
                else "Das Zertifikat der CCU ist noch nicht bestätigt.")
        super().__init__(text)
        self.fingerprint = fingerprint
        self.known = known


class RpcError(CcuError):
    def __init__(self, code, message):
        super().__init__(f"JSON-API Fehler {code}: {message}")
        self.code = code


def split_host(text, https):
    """Zerlegt "adresse[:port]", wirft ValueError bei unbrauchbarer Eingabe."""
    host, sep, port = text.strip().partition(":")
    if not _HOST_RE.match(host):
        raise ValueError("Bitte eine IPv4-Adresse oder einen Hostnamen eingeben.")
    if not sep:
        return host, c.HTTPS_PORT if https else c.HTTP_PORT
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError("Der Port ist ungültig.")
    return host, int(port)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS mit festgehaltenem Fingerabdruck statt Zertifikatskette.

    Die CCU hat ab Werk ein selbst signiertes Zertifikat. Geprüft wird vor dem
    Senden, Anmeldedaten gehen also nie an ein unbekanntes Zertifikat.
    """

    def __init__(self, host, port, timeout, fingerprint):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        super().__init__(host, port, timeout=timeout, context=context)
        self._expected = fingerprint

    def connect(self):
        super().connect()
        actual = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
        if actual != self._expected:
            self.close()
            raise CertificateChanged(actual, self._expected)


class JsonApi:
    """Eine Sitzung auf einer CCU. Darf aus mehreren Threads benutzt werden."""

    def __init__(self, host, https, user, password, fingerprint=""):
        self.host, self.port = split_host(host, https)
        self.https = https
        self.user = user
        self.password = password
        self.fingerprint = fingerprint
        self._sid = ""
        self._login_lock = threading.Lock()

    def _post(self, method, params, timeout):
        if self.https:
            conn = _PinnedHTTPSConnection(self.host, self.port, c.CONNECT_TIMEOUT_S, self.fingerprint)
        else:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=c.CONNECT_TIMEOUT_S)
        body = json.dumps({"version": "1.1", "id": 1, "method": method, "params": params},
                          ensure_ascii=False).encode("utf-8")
        try:
            conn.connect()
            conn.sock.settimeout(timeout)
            conn.request("POST", c.JSON_API_PATH, body, {"Content-Type": "application/json"})
            response = conn.getresponse()
            data = response.read(c.MAX_RESPONSE_BYTES + 1)
        except (OSError, http.client.HTTPException) as err:
            raise ConnectionFailed(f"{self.host} nicht erreichbar: {err or type(err).__name__}") from err
        finally:
            conn.close()
        if response.status in (301, 302, 307, 308) and not self.https:
            raise CcuError("Die CCU leitet auf HTTPS um. Bitte in den Verbindungsdaten HTTPS einschalten.")
        if response.status != 200:
            raise ConnectionFailed(f"{self.host} antwortet mit HTTP {response.status}")
        if len(data) > c.MAX_RESPONSE_BYTES:
            raise CcuError("Die Antwort der CCU ist zu groß.")
        try:
            answer = json.loads(data.decode("utf-8", "replace"), strict=False)
            error = answer["error"]
            if error:
                raise RpcError(int(error["code"]), str(error["message"]))
            return answer["result"]
        except (ValueError, KeyError, TypeError) as err:
            raise ConnectionFailed(f"{self.host} liefert keine gültige JSON-Antwort") from err

    def _login(self, old_sid):
        with self._login_lock:
            if self._sid and self._sid != old_sid:
                return self._sid            # ein anderer Thread war schneller
            self._sid = ""
            try:
                sid = self._post("Session.login",
                                 {"username": self.user, "password": self.password},
                                 c.HTTP_TIMEOUT_S)
            except RpcError as err:
                if err.code == c.RPC_ERROR_LOGIN:
                    raise LoginFailed("Anmeldung abgelehnt: Benutzer oder Kennwort falsch, "
                                      "oder zu viele Sitzungen auf der CCU.") from err
                # 503 kommt auch, wenn alle Sitzungen der CCU vergeben sind
                raise ConnectionFailed("Die CCU nimmt gerade keine Anmeldung an: die ReGa startet "
                                       f"noch oder alle Sitzungen sind belegt ({err})") from err
            if not isinstance(sid, str) or not sid:
                raise LoginFailed("Die CCU hat keine Sitzung vergeben.")
            self._sid = sid
            return sid

    def call(self, method, timeout=c.HTTP_TIMEOUT_S, **params):
        """Ruft eine Methode auf und meldet sich bei abgelaufener Sitzung einmal neu an."""
        sid = self._sid or self._login("")
        try:
            return self._post(method, {"_session_id_": sid, **params}, timeout)
        except RpcError as err:
            if err.code != c.RPC_ERROR_ACCESS:
                raise
        sid = self._login(sid)
        try:
            return self._post(method, {"_session_id_": sid, **params}, timeout)
        except RpcError as err:
            if err.code == c.RPC_ERROR_ACCESS:
                raise LoginFailed("Der Benutzer braucht Administratorrechte.") from err
            raise

    def renew(self):
        if self._sid:
            self.call("Session.renew")

    def logout(self):
        sid, self._sid = self._sid, ""
        if sid:
            try:
                self._post("Session.logout", {"_session_id_": sid}, c.HTTP_TIMEOUT_S)
            except CcuError:
                pass                        # Sitzung läuft auf der CCU von selbst ab
