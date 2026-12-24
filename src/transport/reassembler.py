from __future__ import annotations

from dataclasses import dataclass, field
import time

from transport.packet import VideoPacketHeader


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
        self.max_pending_frames = max_pending_frames
        self.ttl_seconds = ttl_seconds
        self._pending: dict[int, _PendingFrame] = {}
        self._last_completed_frame_id: int = -1
        self._last_frame: ReassembledFrame | None = None

    @property
    def last_frame(self) -> ReassembledFrame | None:
        return self._last_frame

    def add_packet(self, header: VideoPacketHeader, payload: bytes, now: float | None = None) -> ReassembledFrame | None:
        ts_now = time.monotonic() if now is None else now
        self._evict_expired(ts_now)

        # Stariji frejmovi od vec kompletiranog se ignorisu
        if self._last_frame is not None and header.frame_id <= self._last_completed_frame_id:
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
            return None

        # Duplikat se bezbedno zamenjuje / ignorise
        pending.chunks[header.fragment_id] = payload

        if len(pending.chunks) == pending.total_fragments:
            assembled = b"".join(pending.chunks[i] for i in range(pending.total_fragments))
            self._pending.pop(header.frame_id, None)
            # Odbaci starije nepotpune frame
            for older_id in [fid for fid in self._pending if fid < header.frame_id]:
                del self._pending[older_id]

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

    def _evict_expired(self, now: float) -> None:
        expired = [fid for fid, p in self._pending.items() if (now - p.created_at) > self.ttl_seconds]
        for fid in expired:
            del self._pending[fid]

    def _trim_pending(self) -> None:
        while len(self._pending) > self.max_pending_frames:
            oldest_id = min(self._pending)
            del self._pending[oldest_id]