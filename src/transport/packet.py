from __future__ import annotations

from dataclasses import dataclass
import struct

MAGIC = b"VP"
VERSION = 1
DEFAULT_MAX_PAYLOAD = 1400
MAX_UINT16 = 65535
MAX_UINT32 = 4294967295

HEADER_STRUCT = struct.Struct("!2sBBIHHIBBH")
HEADER_SIZE = HEADER_STRUCT.size  # 20 B


class PacketError(ValueError):
    """Neispravan ili ostecen UDP video paket."""


@dataclass(frozen=True)
class VideoPacketHeader:
    frame_id: int
    fragment_id: int
    total_fragments: int
    timestamp: int
    quality: int
    payload_len: int
    flags: int = 0
    reserved: int = 0
    version: int = VERSION
    magic: bytes = MAGIC


def pack_packet(header: VideoPacketHeader, payload: bytes | bytearray | memoryview) -> bytes:
    view = memoryview(payload)
    payload_len = len(view)
    if payload_len == 0 or payload_len > DEFAULT_MAX_PAYLOAD:
        raise PacketError(f"Neispravna duzina payload-a: {payload_len}")
    if header.total_fragments <= 0 or header.total_fragments > MAX_UINT16:
        raise PacketError(f"Neispravan total_fragments: {header.total_fragments}")
    if not (0 <= header.fragment_id < header.total_fragments):
        raise PacketError(f"Neispravan fragment_id: {header.fragment_id}")
    if not (1 <= header.quality <= 100):
        raise PacketError(f"Neispravan quality: {header.quality}")
    if not (0 <= header.frame_id <= MAX_UINT32):
        raise PacketError(f"Neispravan frame_id: {header.frame_id}")
    if not (0 <= header.timestamp <= MAX_UINT32):
        raise PacketError(f"Neispravan timestamp: {header.timestamp}")

    raw_header = HEADER_STRUCT.pack(
        MAGIC,
        VERSION,
        header.flags,
        header.frame_id,
        header.fragment_id,
        header.total_fragments,
        header.timestamp,
        header.quality,
        header.reserved,
        payload_len,
    )
    return raw_header + bytes(view)


def unpack_packet(data: bytes | bytearray | memoryview) -> tuple[VideoPacketHeader, bytes]:
    view = memoryview(data)
    if len(view) <= HEADER_SIZE:
        raise PacketError("Paket je prekratak.")

    magic, version, flags, frame_id, fragment_id, total_fragments, timestamp, quality, reserved, payload_len = (
        HEADER_STRUCT.unpack_from(view, 0)
    )
    if magic != MAGIC:
        raise PacketError(f"Neispravan magic: {magic!r}")
    if version != VERSION:
        raise PacketError(f"Nepodrzana verzija: {version}")
    if total_fragments == 0 or fragment_id >= total_fragments:
        raise PacketError("Neispravni indeksi fragmenata.")
    if not (1 <= quality <= 100):
        raise PacketError(f"Neispravan quality: {quality}")

    payload = view[HEADER_SIZE:]
    if len(payload) != payload_len or payload_len > DEFAULT_MAX_PAYLOAD:
        raise PacketError("Neslaganje duzine payload-a.")

    header = VideoPacketHeader(
        frame_id=frame_id,
        fragment_id=fragment_id,
        total_fragments=total_fragments,
        timestamp=timestamp,
        quality=quality,
        payload_len=payload_len,
        flags=flags,
        reserved=reserved,
        version=version,
        magic=magic,
    )
    return header, bytes(payload)