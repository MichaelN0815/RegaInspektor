"""Verbindung zu einer CCU: ein Thread für Abfragen, einer für das Abo."""

import queue
import threading
import time
from datetime import datetime

from PyQt6.QtCore import QObject, pyqtSignal

from . import catalog, constants as c
from .jsonapi import CcuError, CertificateChanged, ConnectionFailed, JsonApi, LoginFailed
from .rega import Change, Rega

# Art eines Eintrags in der Historie
START, CHANGE, AFTER_GAP, NOTE = "Startwert", "Meldung", "nach Unterbrechung", "Hinweis"


class LiveUnsupported(CcuError):
    """Diese ReGa kennt den Abo-Mechanismus nicht."""


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class CcuSession(QObject):
    """Alle Signale kommen aus den Threads und landen über Qt im GUI-Thread."""

    finished = pyqtSignal(object, object, object)   # Token, Ergebnis, Fehler
    # Das erste Argument ist immer der Name der CCU
    history = pyqtSignal(str, object)                   # [(Art, Change)]
    names = pyqtSignal(str, object)                     # {id: ObjectInfo}
    status = pyqtSignal(str, str, bool)                 # Text, True = keine Verbindung
    live_status = pyqtSignal(str, str, bool)
    system = pyqtSignal(str, object)                    # Rega.system_info()

    def __init__(self, config, password):
        super().__init__()
        self.config = config
        self.api = JsonApi(config.host, config.https, config.user, password, config.fingerprint)
        self.rega = Rega(self.api)
        self._ready = False
        self._jobs = queue.Queue()
        self._newest = {}
        self._stop = threading.Event()
        self._wanted = frozenset()
        self._wake = threading.Event()
        self._prepare_lock = threading.Lock()
        self._current = frozenset()     # gerade abonnierte IDs
        self._last = {}                 # letzter bekannter Stand {id: (Zeit, Wert)}
        self._just_read = {}            # Stand aus der Abfrage nach dem Abonnieren
        self._last_contact = ""
        self._threads = [threading.Thread(target=target, daemon=True)
                         for target in (self._work, self._live)]
        for thread in self._threads:
            thread.start()

    # --- Aufrufe aus der Oberfläche ---------------------------------------------

    def submit(self, slot, token, function):
        """Reiht function(rega) ein. Je Slot zählt nur der neueste Auftrag (None: alle)."""
        if slot is not None:
            self._newest[slot] = token
        self._jobs.put((slot, token, function))

    def watch(self, ids):
        """Legt fest, welche Objekte abonniert sind. Leer beendet das Abo."""
        self._wanted = frozenset(ids)
        self._wake.set()

    def close(self):
        """Stößt das Beenden an, ohne zu warten."""
        self._stop.set()
        self.watch(())
        self._jobs.put(None)

    def disconnect_all(self):
        """Danach kommt nichts mehr in der Oberfläche an."""
        self.blockSignals(True)

    def join(self, timeout):
        deadline = time.monotonic() + timeout
        for thread in self._threads:
            thread.join(max(0.0, deadline - time.monotonic()))

    # --- Abfragen ---------------------------------------------------------------

    def _prepare(self):
        with self._prepare_lock:
            if not self._ready:
                self.status.emit(self.config.name, "verbinde ...", False)
                self.rega.prepare()
                self.system.emit(self.config.name, self.rega.system_info())
                self._ready = True
                self._show_connected()

    def _show_connected(self):
        self.status.emit(self.config.name, f"verbunden, ReGaHss {self.rega.build}", False)

    def _show_failed(self, err):
        self.status.emit(self.config.name, str(err), isinstance(err, ConnectionFailed))

    def _work(self):
        last_renew = time.monotonic()
        while True:
            try:
                job = self._jobs.get(timeout=c.SESSION_RENEW_S)
            except queue.Empty:
                job = ()
            if job is None:
                break
            if time.monotonic() - last_renew >= c.SESSION_RENEW_S:
                last_renew = time.monotonic()
                self._renew()
            if not job:
                continue
            slot, token, function = job
            if slot is not None and self._newest.get(slot) is not token:
                continue
            try:
                self._prepare()
                result = function(self.rega)
                self._show_connected()
                self.finished.emit(token, result, None)
            except CcuError as err:
                self._show_failed(err)
                self.finished.emit(token, None, err)
            except Exception as err:    # der Thread darf an einem Fehler nicht sterben
                self.finished.emit(token, None, CcuError(f"Interner Fehler: {err!r}"))
        self._threads[1].join(c.SHUTDOWN_WAIT_S)    # erst Abo abmelden, dann die Sitzung
        self.api.logout()

    def _renew(self):
        if not self._ready:
            return
        try:
            self.api.renew()
            self._show_connected()
        except CcuError as err:
            self._show_failed(err)

    # --- Abo ----------------------------------------------------------------------
    #
    # Eine Antwort, die auf dem Weg verloren geht, ist weg: ReGa hat sie dem
    # wartenden Poll übergeben und zählt sie nicht als verloren. Nach jedem Fehler
    # wird der Client deshalb nicht weiterbenutzt, sondern neu angemeldet und alles
    # neu gelesen. Der alte Client verfällt auf der CCU von selbst.

    def _live(self):
        gap_since = ""
        failures = 0
        while not self._stop.is_set():
            if not self._wanted:
                self._last.clear()
                gap_since, failures = "", 0
                self._wait_for_wake()
                continue
            self._last_contact = ""
            try:
                self._subscribe_and_poll(gap_since)
                gap_since, failures = "", 0
            except (LoginFailed, CertificateChanged, LiveUnsupported) as err:
                # nicht wiederholen, sonst sperrt sich der Benutzer womöglich aus
                self.live_status.emit(self.config.name, f"Live aus: {err}", False)
                self._wait_for_wake()
            except Exception as err:
                if self._last_contact:
                    gap_since, failures = self._last_contact, 0
                self._ready = False     # nach einem Update kann die ReGa eine andere sein
                delay = c.RECONNECT_DELAYS_S[min(failures, len(c.RECONNECT_DELAYS_S) - 1)]
                failures += 1
                self.live_status.emit(self.config.name, f"Live unterbrochen ({err}), neuer Versuch in {delay} s",
                                      True)
                self._stop.wait(delay)

    def _wait_for_wake(self):
        while not self._stop.is_set():
            if self._wake.wait(1):
                self._wake.clear()
                return

    def _subscribe_and_poll(self, gap_since):
        self._prepare()
        if not self.rega.can_subscribe:
            raise LiveUnsupported("Das Abo braucht ReGaHss ab "
                                  f"R1.00.0388.{c.LIVE_MIN_BUILD:04d}")
        client = self.rega.subscribe()
        self._current = frozenset()
        if gap_since:
            self._note(f"Verbindung unterbrochen zwischen {gap_since} und {now_text()}, "
                       "Zwischenwerte fehlen")
        self._change_subscription(client, AFTER_GAP)
        while self._wanted and not self._stop.is_set():
            self._change_subscription(client, START)
            self._last_contact = now_text()
            self._poll_once(client)
        # Hier wartet kein Poll mehr. Abmelden während eines Polls würde ReGaHss
        # als Warnung ins Log schreiben.
        self.rega.unsubscribe(client)
        self.live_status.emit(self.config.name, "Live aus", False)

    def _change_subscription(self, client, kind):
        wanted = self._wanted
        removed, added = self._current - wanted, wanted - self._current
        if removed:
            self.rega.remove_ids(client, removed)
            for oid in removed:
                self._last.pop(oid, None)
        if added:
            # erst abonnieren, dann lesen: dazwischen geht nichts verloren
            self.rega.add_ids(client, added)
            self._read_current(added, kind)
        self._current = wanted
        if removed or added:
            self.live_status.emit(self.config.name, f"Live: {len(wanted)} Objekte", False)

    def _read_current(self, ids, kind):
        infos = self.rega.describe(ids)
        self.names.emit(self.config.name, infos)
        entries = []
        for oid, info in infos.items():
            state = (info.time, info.value)
            if self._last.get(oid) != state:
                if info.text != catalog.NO_VALUE:
                    entries.append((kind if oid in self._last else START, Change(oid, *state)))
                self._last[oid] = self._just_read[oid] = state
        if entries:
            self.history.emit(self.config.name, sorted(entries, key=lambda entry: entry[1].time))

    def _poll_once(self, client):
        # Der Poll wartet in einem eigenen Thread, damit neu gewählte Objekte
        # sofort dazukommen und nicht erst nach der Wartezeit.
        result = queue.Queue()

        def poll():
            try:
                result.put((self.rega.poll(client), None))
            except Exception as err:
                result.put((None, err))

        threading.Thread(target=poll, daemon=True).start()
        while result.empty():
            if self._wake.wait(c.WAKE_INTERVAL_S):
                self._wake.clear()
                if self._wanted and not self._stop.is_set():
                    self._change_subscription(client, START)
        answer, error = result.get()
        if error:
            raise error
        changes, lost = answer
        entries = []
        for change in changes:
            state = (change.time, change.value)
            # dieselbe Meldung kann schon als Startwert gelesen worden sein
            if change.id in self._current and self._just_read.pop(change.id, None) != state:
                entries.append((CHANGE, change))
                self._last[change.id] = state
        if entries:
            self.history.emit(self.config.name, entries)
        if lost:
            self._note(f"{lost} Änderungen verloren, der Puffer der ReGa war voll")
            self._read_current(self._current, AFTER_GAP)

    def _note(self, text):
        self.history.emit(self.config.name, [(NOTE, Change("", now_text(), text))])
