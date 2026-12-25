from __future__ import annotations

from dataclasses import dataclass, field
import math
import time
from typing import Any, Callable

from transport.packet import PacketError, VideoPacketHeader, unpack_packet


@dataclass
class _PendingFrame:
    total_fragments: int
    timestamp: int
    quality: int
    created_at: float
    chunks: dict[int, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class ReassembledFrame:
    frame_id: int
    timestamp: int
    quality: int
    data: bytes


class FrameReassembler:
    def __init__(self, *, max_pending_frames: int = 8, ttl_seconds: float = 0.5):
        if (
            isinstance(max_pending_frames, bool)
            or not isinstance(max_pending_frames, int)
            or max_pending_frames < 1
        ):
            raise ValueError("max_pending_frames mora biti pozitivan cijeli broj")
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, (int, float))
            or not math.isfinite(float(ttl_seconds))
            or float(ttl_seconds) <= 0.0
        ):
            raise ValueError("ttl_seconds mora biti konačan pozitivan broj")

        self.max_pending_frames = max_pending_frames
        self.ttl_seconds = float(ttl_seconds)
        self._pending: dict[int, _PendingFrame] = {}
        self._last_completed_frame_id: int = -1
        self._last_frame: ReassembledFrame | None = None
        self._dropped_frames: int = 0
        self._duplicate_fragments: int = 0
        self._invalid_packets: int = 0

    @property
    def last_frame(self) -> ReassembledFrame | None:
        return self._last_frame

    @property
    def pending_frame_count(self) -> int:
        """Broj nepotpunih frejmova koji trenutno čekaju u memoriji."""
        return len(self._pending)

    @property
    def pending_bytes(self) -> int:
        """Ukupna količina podataka (u bajtovima) nepotpunih frejmova u memoriji."""
        return sum(
            len(chunk)
            for pending in self._pending.values()
            for chunk in pending.chunks.values()
        )

    @property
    def dropped_frames(self) -> int:
        return self._dropped_frames

    @property
    def duplicate_fragments(self) -> int:
        return self._duplicate_fragments

    @property
    def invalid_packets(self) -> int:
        return self._invalid_packets

    def cleanup_expired(self, now: float | None = None) -> list[int]:
        """Odbacuje nepotpune frejmove kojima je istekao TTL i oslobađa memoriju."""
        ts_now = time.monotonic() if now is None else now
        return self._evict_expired(ts_now)

    def add_datagram(
        self, datagram: bytes | bytearray | memoryview, now: float | None = None
    ) -> ReassembledFrame | None:
        """Raspakuje sirovi UDP datagram i dodaje fragment u bafer; neispravne ignoriše."""
        try:
            header, payload = unpack_packet(datagram)
        except PacketError:
            self._invalid_packets += 1
            return None
        return self.add_packet(header, payload, now=now)

    def add_packet(
        self, header: VideoPacketHeader, payload: bytes, now: float | None = None
    ) -> ReassembledFrame | None:
        ts_now = time.monotonic() if now is None else now
        self._evict_expired(ts_now)

        if header.total_fragments <= 0 or not (0 <= header.fragment_id < header.total_fragments):
            self._invalid_packets += 1
            return None

        # Stariji frejmovi od vec kompletiranog se ignorisu
        if self._last_frame is not None and header.frame_id <= self._last_completed_frame_id:
            if header.frame_id == self._last_completed_frame_id:
                self._duplicate_fragments += 1
            return None

        pending = self._pending.get(header.frame_id)
        if pending is None:
            pending = _PendingFrame(
                total_fragments=header.total_fragments,
                timestamp=header.timestamp,
                quality=header.quality,
                created_at=ts_now,
            )
            self._pending[header.frame_id] = pending
        elif pending.total_fragments != header.total_fragments:
            self._invalid_packets += 1
            return None

        # Duplikat se bezbedno zamenjuje / ignorise bez dupliranja podataka
        if header.fragment_id in pending.chunks:
            self._duplicate_fragments += 1
        pending.chunks[header.fragment_id] = payload

        if len(pending.chunks) == pending.total_fragments:
            assembled = b"".join(pending.chunks[i] for i in range(pending.total_fragments))
            pending.chunks.clear()
            self._pending.pop(header.frame_id, None)

            # Odbaci starije nepotpune frejmove i oslobodi memoriju
            for older_id in [fid for fid in self._pending if fid < header.frame_id]:
                self._discard_pending(older_id)

            self._last_completed_frame_id = header.frame_id
            frame = ReassembledFrame(
                frame_id=header.frame_id,
                timestamp=pending.timestamp,
                quality=pending.quality,
                data=assembled,
            )
            self._last_frame = frame
            return frame

        self._trim_pending()
        return None

    def _evict_expired(self, now: float) -> list[int]:
        expired = [
            fid
            for fid, p in self._pending.items()
            if (now - p.created_at) > self.ttl_seconds
        ]
        for fid in expired:
            self._discard_pending(fid)
        return expired

    def _trim_pending(self) -> None:
        while len(self._pending) > self.max_pending_frames:
            oldest_id = min(self._pending)
            self._discard_pending(oldest_id)

    def _discard_pending(self, frame_id: int) -> None:
        pending = self._pending.pop(frame_id, None)
        if pending is not None:
            pending.chunks.clear()
            self._dropped_frames += 1


class SafeFrameDecoder:
    """Povezuje sastavljanje paketa i dekodiranje uz zadržavanje posljednjeg ispravnog frejma."""

    def __init__(
        self,
        reassembler: FrameReassembler | None = None,
        decoder: Callable[[bytes], Any] | None = None,
    ):
        self.reassembler = reassembler if reassembler is not None else FrameReassembler()
        self._decoder = decoder
        self._last_decoded_frame: Any = None
        self._decode_errors: int = 0

    @property
    def last_decoded_frame(self) -> Any:
        """Posljednji uspješno rekonstruisani i dekodirani frejm."""
        return self._last_decoded_frame

    @property
    def decode_errors(self) -> int:
        return self._decode_errors

    def process_datagram(
        self, datagram: bytes | bytearray | memoryview, now: float | None = None
    ) -> Any:
        """Obrađuje UDP datagram; nepotpun ili oštećen frejm nikad ne šalje dekoderu."""
        frame = self.reassembler.add_datagram(datagram, now=now)
        if frame is None:
            return None

        if self._decoder is None:
            self._last_decoded_frame = frame.data
            return frame.data

        try:
            decoded = self._decoder(frame.data)
        except Exception:
            self._decode_errors += 1
            return None

        if decoded is None:
            return None

        self._last_decoded_frame = decoded
        return decoded

    def frame_for_display(
        self, datagram: bytes | bytearray | memoryview | None = None, now: float | None = None
    ) -> Any:
        """Ako novi frejm nije dostupan ili nije ispravan, vraća posljednji ispravan."""
        if datagram is not None:
            self.process_datagram(datagram, now=now)
        return self._last_decoded_frame