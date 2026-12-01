"""TCP veza klijenta prema registraru."""

import socket

from signaling import message as msg


class RegistrarConnection:
    def __init__(self, host: str, port: int, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock = None
        self._file = None
        self._sequence = 0

    @property
    def connected(self):
        return self._sock is not None

    def connect(self):
        self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self._file = self._sock.makefile("rb")

    def local_address(self) -> str:
        ip, port = self._sock.getsockname()[:2]
        return f"{ip}:{port}"

    def next_sequence(self) -> int:
        self._sequence += 1
        return self._sequence

    def send(self, message: dict):
        self._sock.sendall(msg.encode(message))

    def receive(self) -> dict:
        line = self._file.readline(msg.MAX_MESSAGE_SIZE + 1)
        if not line:
            raise ConnectionError("registrar je zatvorio konekciju")
        return msg.decode(line)

    def request(self, message: dict) -> dict:
        """Pošalje zahtjev i sačeka odgovor."""
        self.send(message)
        return self.receive()

    def register(self, username: str, reply_address: str | None = None) -> dict:
        request = msg.make_request(
            msg.REGISTER,
            username,
            msg.REGISTRAR_NAME,
            call_id=msg.new_call_id("reg-"),
            sequence=self.next_sequence(),
            reply_address=reply_address or self.local_address(),
        )
        return self.request(request)

    def close(self):
        if self._file:
            self._file.close()
        if self._sock:
            self._sock.close()
        self._sock = None
        self._file = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()
