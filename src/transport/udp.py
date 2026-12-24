from __future__ import annotations

from dataclasses import dataclass
import socket
import threading

from transport.fragmenter import fragment_frame
from transport.packet import DEFAULT_MAX_PAYLOAD, HEADER_SIZE, PacketError, unpack_packet
from transport.reassembler import FrameReassembler, ReassembledFrame


@dataclass(frozen=True)
class TransportConfig:
    bind_host: str = "0.0.0.0"
    bind_port: int = 0
    remote_host: str = "127.0.0.1"
    remote_port: int = 5001
    recv_timeout: float = 0.2
    max_payload: int = DEFAULT_MAX_PAYLOAD


class UdpVideoSender:
    def __init__(self, remote_host: str, remote_port: int, *, max_payload: int = DEFAULT_MAX_PAYLOAD):
        self.remote_host = remote_host
        self.remote_port = int(remote_port)
        self.max_payload = max_payload
        self._sock: socket.socket | None = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._lock = threading.Lock()

    def send_frame(self, encoded_frame: bytes, *, frame_id: int, timestamp: int, quality: int) -> int:
        packets = fragment_frame(
            encoded_frame,
            frame_id=frame_id,
            timestamp=timestamp,
            quality=quality,
            max_payload=self.max_payload,
        )
        sent = 0
        with self._lock:
            if self._sock is None:
                raise OSError("UDP sender socket je zatvoren.")
            for pkt in packets:
                self._sock.sendto(pkt, (self.remote_host, self.remote_port))
                sent += 1
        return sent

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None


class UdpVideoReceiver:
    def __init__(self, bind_host: str = "0.0.0.0", bind_port: int = 0, *, timeout: float = 0.2):
        self.bind_host = bind_host
        self._sock: socket.socket | None = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.settimeout(timeout)
        self._sock.bind((bind_host, int(bind_port)))
        self.bind_port: int = self._sock.getsockname()[1]
        self.reassembler = FrameReassembler()
        self._lock = threading.Lock()

    def recv_frame(self) -> ReassembledFrame | None:
        while True:
            with self._lock:
                sock = self._sock
            if sock is None:
                return None
            try:
                data, _addr = sock.recvfrom(HEADER_SIZE + DEFAULT_MAX_PAYLOAD + 64)
            except TimeoutError:
                return None
            except OSError:
                return None

            try:
                header, payload = unpack_packet(data)
            except PacketError:
                continue

            frame = self.reassembler.add_packet(header, payload)
            if frame is not None:
                return frame

    def close(self) -> None:
        with self._lock:
            if self._sock is not None:
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None