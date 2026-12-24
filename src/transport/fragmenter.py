
"""Fragmentacija kodiranog video frejma u UDP pakete."""

from transport.packet import (
    DEFAULT_MAX_PAYLOAD,
    MAX_UINT16,
    VideoPacketHeader,
    pack_packet,
)


def fragment_frame(
    encoded_frame: bytes,
    *,
    frame_id: int,
    timestamp: int,
    quality: int,
    max_payload: int = DEFAULT_MAX_PAYLOAD,
) -> list[bytes]:
    """
    Dijeli kodirani frejm na UDP pakete.

    Svaki paket sadrzi zaglavlje i dio originalnog frejma.
    """

    if not isinstance(encoded_frame, (bytes, bytearray, memoryview)):
        raise TypeError("Kodirani frejm mora biti bytes-like objekat.")

    if not encoded_frame:
        raise ValueError("Kodirani frejm ne smije biti prazan.")

    if (
        isinstance(max_payload, bool)
        or not isinstance(max_payload, int)
        or not 1 <= max_payload <= DEFAULT_MAX_PAYLOAD
    ):
        raise ValueError(
            f"max_payload mora biti u intervalu [1, {DEFAULT_MAX_PAYLOAD}]."
        )

    encoded_frame = bytes(encoded_frame)

    total_fragments = (
        len(encoded_frame) + max_payload - 1
    ) // max_payload

    if total_fragments > MAX_UINT16:
        raise ValueError("Prekoracen maksimalan broj fragmenata.")

    packets = []

    for fragment_id, start in enumerate(
        range(0, len(encoded_frame), max_payload)
    ):
        payload = encoded_frame[start:start + max_payload]

        header = VideoPacketHeader(
            frame_id=frame_id,
            fragment_id=fragment_id,
            total_fragments=total_fragments,
            timestamp=timestamp,
            quality=quality,
            payload_len=len(payload),
        )

        packets.append(pack_packet(header, payload))

    return packets
