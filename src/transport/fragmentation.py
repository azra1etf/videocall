"""Fragmentacija kodiranog video frejma za UDP prenos."""

MAX_PAYLOAD_SIZE = 1400
MAX_FRAGMENTS = 65535


def split_frame(encoded_frame: bytes) -> list[bytes]:
    """
    Dijeli kodirani video frejm na fragmente
    velicine najvise 1400 bajtova.
    """

    if not isinstance(encoded_frame, bytes):
        raise TypeError("Kodirani frejm mora biti tipa bytes.")

    if not encoded_frame:
        raise ValueError("Kodirani frejm ne smije biti prazan.")

    total_fragments = (
        len(encoded_frame) + MAX_PAYLOAD_SIZE - 1
    ) // MAX_PAYLOAD_SIZE

    if total_fragments > MAX_FRAGMENTS:
        raise ValueError("Prekoracen maksimalan broj fragmenata.")

    fragments = []

    for start in range(0, len(encoded_frame), MAX_PAYLOAD_SIZE):
        fragment = encoded_frame[start:start + MAX_PAYLOAD_SIZE]
        fragments.append(fragment)

    return fragments