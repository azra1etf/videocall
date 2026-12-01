"""Lokalna mašina stanja signalizacijskog poziva."""

import threading

from signaling import message as msg
from client.connection import ConnectionClosedError, ResponseTimeoutError

UNREGISTERED = "UNREGISTERED"
IDLE = "IDLE"
CALLING = "CALLING"
RINGING = "RINGING"
INCOMING = "INCOMING"
WAIT_ACK = "WAIT_ACK"
IN_CALL = "IN_CALL"
TERMINATING = "TERMINATING"


class CallController:
    def __init__(self, connection, notify=None):
        self.connection = connection
        self._notify_callback = notify
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._state = UNREGISTERED
        self._username = None
        self._call = None

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def username(self):
        with self._lock:
            return self._username

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._event_loop, name="call-events", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)

    def register(self, username, timeout=None):
        if not self.connection.connected:
            self.connection.connect()
        response = self.connection.register(username, timeout=timeout)
        if response["status_code"] == msg.OK[0]:
            with self._lock:
                self._username = username
                if self._call is None:
                    self._state = IDLE
            self._notify(f"Registrovan kao {username}.")
            return True
        self._notify(f"Registracija nije uspjela: {response['status_code']} {response['status_phrase']}")
        return False

    def call(self, peer):
        with self._lock:
            if self._state != IDLE:
                return self._invalid("Poziv je dozvoljen samo kada ste slobodni.")
            request = msg.make_request(msg.INVITE, self._username, peer,
                                       call_id=msg.new_call_id("call-"),
                                       sequence=self.connection.next_sequence())
            self._call = {"id": request["call_id"], "peer": peer, "role": "caller"}
            self._state = CALLING
        try:
            key = self.connection.send_request(request)
        except (ConnectionError, OSError) as exc:
            self._clear_call()
            self._notify(f"Poziv nije poslan: {exc}")
            return False
        self._wait_final(key, self._outgoing_final)
        self._notify(f"Pozivanje korisnika {peer}.")
        return True

    def accept(self):
        with self._lock:
            if self._state != INCOMING:
                return self._invalid("Nema dolaznog poziva za prihvatanje.")
            request = self._call["invite"]
            self._state = WAIT_ACK
        self.connection.send(msg.make_response(request, msg.ACCEPTED, sender=self._username))
        self._notify("Poziv prihvaćen; čeka se potvrda pozivaoca.")
        return True

    def reject(self):
        with self._lock:
            if self._state != INCOMING:
                return self._invalid("Nema dolaznog poziva za odbijanje.")
            request = self._call["invite"]
        self.connection.send(msg.make_response(request, msg.REJECTED, sender=self._username))
        self._clear_call()
        self._notify("Poziv je odbijen.")
        return True

    def hangup(self):
        with self._lock:
            if self._state != IN_CALL:
                return self._invalid("Prekid je dozvoljen samo tokom aktivnog poziva.")
            call = dict(self._call)
            request = msg.make_request(msg.BYE, self._username, call["peer"], call_id=call["id"],
                                       sequence=self.connection.next_sequence())
            self._state = TERMINATING
        try:
            key = self.connection.send_request(request)
        except (ConnectionError, OSError) as exc:
            self._clear_call()
            self._notify(f"Prekid nije poslan: {exc}")
            return False
        self._wait_final(key, self._bye_final)
        return True

    def _wait_final(self, key, handler):
        def wait():
            try:
                handler(self.connection.wait_for_response(key, timeout=None))
            except (ConnectionClosedError, ResponseTimeoutError, OSError) as exc:
                self._clear_call()
                self._notify(f"Veza ili signalizacija je prekinuta: {exc}")
        threading.Thread(target=wait, name="call-response", daemon=True).start()

    def _event_loop(self):
        while not self._stop.is_set():
            try:
                event = self.connection.get_event(timeout=0.2)
            except ResponseTimeoutError:
                continue
            except (ConnectionClosedError, OSError, msg.ProtocolError) as exc:
                self._clear_call(unregister=True)
                self._notify(f"Veza s registrarom je zatvorena: {exc}")
                return
            self._handle_event(event)

    def _handle_event(self, event):
        if event["type"] == msg.REQUEST:
            if event["method"] == msg.INVITE:
                self._incoming_invite(event)
            elif event["method"] == msg.ACK:
                self._incoming_ack(event)
            elif event["method"] == msg.BYE:
                self._incoming_bye(event)
        elif event["method"] == msg.INVITE and event["status_code"] == msg.RINGING[0]:
            with self._lock:
                if self._matches(event, "caller") and self._state == CALLING:
                    self._state = RINGING
                    text = "Pozvani korisnik prima poziv."
                else:
                    text = None
            if text:
                self._notify(text)

    def _incoming_invite(self, event):
        with self._lock:
            if self._state != IDLE or event["to"] != self._username:
                return
            self._call = {"id": event["call_id"], "peer": event["from"], "role": "callee", "invite": event}
            self._state = INCOMING
        self.connection.send(msg.make_response(event, msg.RINGING, sender=self._username))
        self._notify(f"Dolazni poziv od {event['from']}. Upišite accept ili reject.")

    def _incoming_ack(self, event):
        with self._lock:
            if self._matches(event, "callee") and self._state == WAIT_ACK:
                self._state = IN_CALL
                text = "Poziv je uspostavljen."
            else:
                text = None
        if text:
            self._notify(text)

    def _incoming_bye(self, event):
        with self._lock:
            if not self._matches(event) or self._state not in (IN_CALL, TERMINATING):
                return
            username = self._username
        self.connection.send(msg.make_response(event, msg.OK, sender=username))
        self._clear_call()
        self._notify("Sagovornik je završio poziv.")

    def _outgoing_final(self, response):
        with self._lock:
            is_registrar_error = response["from"] == msg.REGISTRAR_NAME
            if (not self._matches(response, "caller") and not is_registrar_error) or self._state not in (CALLING, RINGING):
                return
            if (response["status_code"], response["status_phrase"]) == msg.ACCEPTED:
                ack = msg.make_request(msg.ACK, self._username, self._call["peer"],
                                       call_id=self._call["id"], sequence=self.connection.next_sequence())
                self.connection.send(ack)
                self._state = IN_CALL
                text = "Poziv je uspostavljen."
            else:
                text = f"Poziv nije uspio: {response['status_code']} {response['status_phrase']}"
                self._call = None
                self._state = IDLE
        self._notify(text)

    def _bye_final(self, response):
        with self._lock:
            if self._matches(response) and self._state == TERMINATING and response["status_code"] == msg.OK[0]:
                self._call = None
                self._state = IDLE
                text = "Poziv je završen."
            else:
                return
        self._notify(text)

    def _matches(self, message, role=None):
        if self._call is None or message["call_id"] != self._call["id"]:
            return False
        if role and self._call["role"] != role:
            return False
        return message["from"] == self._call["peer"] or message["to"] == self._call["peer"]

    def _clear_call(self, unregister=False):
        with self._lock:
            self._call = None
            self._state = UNREGISTERED if unregister else (IDLE if self._username else UNREGISTERED)

    def _invalid(self, text):
        self._notify(text)
        return False

    def _notify(self, text):
        if self._notify_callback:
            self._notify_callback(text)
