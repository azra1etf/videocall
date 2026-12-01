"""TCP veza klijenta prema registraru sa pozadinskim prijemnikom."""

from dataclasses import dataclass, field
import queue
import socket
import threading
from typing import NamedTuple

from signaling import message as msg


class ConnectionClosedError(ConnectionError):
    """Veza je zatvorena prije nego što je poruka mogla biti primljena."""


class ResponseTimeoutError(TimeoutError):
    """Nije stigao korelirani odgovor u zadanom vremenu."""


class ResponseKey(NamedTuple):
    method: str
    call_id: str
    sequence: int


@dataclass
class _PendingResponse:
    ready: threading.Event = field(default_factory=threading.Event)
    expected_senders: frozenset[str] = field(default_factory=frozenset)
    response: dict | None = None
    error: BaseException | None = None


class RegistrarConnection:
    """Dugotrajna TCP veza s jednim vlasnikom prijema.

    ``get_event()`` vraća nenajavljene zahtjeve i odgovore koji ne pripadaju
    operaciji koja trenutno čeka. ``request()`` i ``wait_for_response()``
    odgovore povezuju po metodi, ``call_id`` i rednom broju.
    """

    def __init__(self, host: str, port: int, timeout: float = 5.0,
                 *, event_queue_size: int = 100):
        self.host = host
        self.port = port
        self.connect_timeout = timeout
        self.response_timeout = timeout
        self._event_queue_size = event_queue_size
        self._sock: socket.socket | None = None
        self._receiver: threading.Thread | None = None
        self._sequence = 0
        self._pending: dict[ResponseKey, _PendingResponse] = {}
        self._retired: set[ResponseKey] = set()
        self._events: queue.Queue[dict] = queue.Queue(maxsize=event_queue_size)
        self._state_lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._sequence_lock = threading.Lock()
        self._closed = threading.Event()
        self._disconnect_error: BaseException | None = None

    @property
    def connected(self) -> bool:
        with self._state_lock:
            return self._sock is not None and not self._closed.is_set()

    @property
    def disconnect_error(self) -> BaseException | None:
        """Razlog prekida, odnosno ``None`` dok je veza aktivna."""
        with self._state_lock:
            return self._disconnect_error

    def wait_closed(self, timeout: float | None = None) -> bool:
        """Sačekaj prekid veze; vraća ``True`` ako je veza zatvorena."""
        return self._closed.wait(timeout)

    def connect(self):
        """Otvori TCP vezu i pokreni jedini prijemnik za tu vezu."""
        with self._state_lock:
            if self._sock is not None and not self._closed.is_set():
                return

        sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
        # Timeout se odnosi samo na connect. Otvorena signalizacijska veza smije
        # neograničeno čekati poruke u prijemnoj niti.
        sock.settimeout(None)
        with self._state_lock:
            self._sock = sock
            self._closed.clear()
            self._disconnect_error = None
            self._pending.clear()
            self._retired.clear()
            self._events = queue.Queue(maxsize=self._event_queue_size)
            receiver = threading.Thread(
                target=self._receive_loop, args=(sock,), name="registrar-receiver", daemon=True
            )
            self._receiver = receiver
        receiver.start()

    def local_address(self) -> str:
        with self._state_lock:
            sock = self._sock
        if sock is None:
            raise ConnectionClosedError("veza s registrarom nije otvorena")
        ip, port = sock.getsockname()[:2]
        return f"{ip}:{port}"

    def next_sequence(self) -> int:
        with self._sequence_lock:
            self._sequence += 1
            return self._sequence

    def send(self, message: dict):
        """Pošalji jednu cjelovitu, validiranu protokolsku poruku."""
        raw = msg.encode(message)
        with self._send_lock:
            with self._state_lock:
                sock = self._sock
                closed = self._closed.is_set()
            if sock is None or closed:
                raise ConnectionClosedError("veza s registrarom nije otvorena")
            try:
                sock.sendall(raw)
            except OSError as exc:
                self._disconnect(sock, ConnectionClosedError(str(exc)))
                raise ConnectionClosedError("slanje prema registraru nije uspjelo") from exc

    def send_request(self, message: dict) -> ResponseKey:
        """Pošalji zahtjev i pripremi čekanje njegovog koreliranog odgovora."""
        if message["type"] != msg.REQUEST:
            raise ValueError("send_request očekuje REQUEST poruku")
        key = self._response_key(message)
        pending = _PendingResponse(
            # Registrar može vratiti vlastitu grešku i za zahtjev koji je
            # inače namijenjen drugom klijentu.
            expected_senders=frozenset({message["to"], msg.REGISTRAR_NAME}),
        )
        with self._state_lock:
            if key in self._pending or key in self._retired:
                raise ValueError("identifikator zahtjeva je već iskorišten")
            if self._closed.is_set() or self._sock is None:
                raise ConnectionClosedError("veza s registrarom nije otvorena")
            self._pending[key] = pending
        try:
            self.send(message)
        except BaseException:
            self._retire_pending(key, pending)
            raise
        return key

    def wait_for_response(self, key: ResponseKey, timeout: float | None = None) -> dict:
        """Sačekaj odgovor za ključ vraćen iz :meth:`send_request`."""
        with self._state_lock:
            pending = self._pending.get(key)
            closed = self._closed.is_set()
            disconnect_error = self._disconnect_error
        if pending is None:
            if closed:
                raise disconnect_error or ConnectionClosedError("veza je zatvorena")
            raise ValueError("nema neriješenog zahtjeva za dati ključ")
        delay = timeout
        if not pending.ready.wait(delay):
            # Odgovor može stići baš na granici timeouta. Pod istim lockom
            # kao dispatcher odlučujemo da li je zaista zakasnio.
            with self._state_lock:
                if not pending.ready.is_set():
                    if self._pending.get(key) is pending:
                        del self._pending[key]
                        self._retired.add(key)
                    raise ResponseTimeoutError("odgovor registrara nije stigao na vrijeme")
        self._retire_pending(key, pending)
        if pending.error is not None:
            raise pending.error
        return pending.response

    def request(self, message: dict, timeout: float | None = None) -> dict:
        """Pošalji zahtjev i sačekaj njegov konačni korelirani odgovor."""
        delay = self.response_timeout if timeout is None else timeout
        return self.wait_for_response(self.send_request(message), delay)

    def get_event(self, timeout: float | None = None) -> dict:
        """Vrati sljedeći nenajavljeni zahtjev ili nekorelirani odgovor."""
        try:
            return self._events.get(timeout=timeout)
        except queue.Empty as exc:
            if self._closed.is_set():
                error = self.disconnect_error or ConnectionClosedError("veza je zatvorena")
                raise error
            raise ResponseTimeoutError("nema dolazne signalizacijske poruke") from exc

    def receive(self, timeout: float | None = None) -> dict:
        """Kompatibilni API: čita već raspoređeni događaj, nikad socket."""
        return self.get_event(timeout)

    def register(self, username: str, reply_address: str | None = None,
                 timeout: float | None = None) -> dict:
        request = msg.make_request(
            msg.REGISTER,
            username,
            msg.REGISTRAR_NAME,
            call_id=msg.new_call_id("reg-"),
            sequence=self.next_sequence(),
            reply_address=reply_address or self.local_address(),
        )
        return self.request(request, timeout)

    def close(self):
        """Idempotentno zaustavi prijemnik i oslobodi čekajuće operacije."""
        with self._state_lock:
            sock = self._sock
        if sock is not None:
            self._disconnect(sock, ConnectionClosedError("vezu je zatvorio klijent"))
        receiver = self._receiver
        if receiver is not None and receiver is not threading.current_thread():
            receiver.join(timeout=1)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def _receive_loop(self, sock: socket.socket):
        buffer = bytearray()
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    raise ConnectionClosedError("registrar je zatvorio konekciju")
                buffer.extend(data)
                while True:
                    newline = buffer.find(b"\n")
                    if newline < 0:
                        if len(buffer) > msg.MAX_MESSAGE_SIZE:
                            raise msg.ProtocolError("poruka je prevelika")
                        break
                    raw = bytes(buffer[:newline + 1])
                    del buffer[:newline + 1]
                    if len(raw) > msg.MAX_MESSAGE_SIZE:
                        raise msg.ProtocolError("poruka je prevelika")
                    self._dispatch(msg.decode(raw))
        except (OSError, msg.ProtocolError, ConnectionError) as exc:
            self._disconnect(sock, exc)

    def _dispatch(self, message: dict):
        if message["type"] == msg.RESPONSE and not self._is_provisional(message):
            key = self._response_key(message)
            with self._state_lock:
                pending = self._pending.get(key)
                if (pending is not None
                        and message["from"] in pending.expected_senders):
                    pending.response = message
                    pending.ready.set()
                    return
        self._put_event(message)

    @staticmethod
    def _is_provisional(message: dict) -> bool:
        return (message["method"] == msg.INVITE
                and (message["status_code"], message["status_phrase"]) == msg.RINGING)

    @staticmethod
    def _response_key(message: dict) -> ResponseKey:
        return ResponseKey(message["method"], message["call_id"], message["sequence"])

    def _put_event(self, message: dict):
        try:
            self._events.put_nowait(message)
        except queue.Full:
            self._disconnect(
                self._sock,
                ConnectionClosedError("red dolaznih signalizacijskih poruka je pun"),
            )

    def _retire_pending(self, key: ResponseKey, pending: _PendingResponse):
        with self._state_lock:
            if self._pending.get(key) is pending:
                del self._pending[key]
                self._retired.add(key)

    def _disconnect(self, sock: socket.socket | None, error: BaseException):
        with self._state_lock:
            # Stara prijemna nit ne smije zatvoriti novu konekciju nakon reconnecta.
            if sock is not None and self._sock is not sock:
                return
            if self._closed.is_set():
                return
            self._closed.set()
            self._disconnect_error = error
            pending = list(self._pending.values())
            self._pending.clear()
            self._retired.clear()
            self._sock = None
        for item in pending:
            item.error = error
            item.ready.set()
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
