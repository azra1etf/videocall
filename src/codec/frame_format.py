from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib
import numpy as np

MAGIC = b"VDCF"
VERSION = 1
EXPECTED_WIDTH = 320
EXPECTED_HEIGHT = 240

HEADER_STRUCT = struct.Struct("!4sBHHB")
HEADER_SIZE = HEADER_STRUCT.size
MIN_FRAME_SIZE = HEADER_SIZE + 1  # 11 B (10 B zaglavlje + minimalni zlib tok)

Y_BLOCKS = 1200   # (240 / 8) * (320 / 8)
C_BLOCKS = 300    # (120 / 8) * (160 / 8)
BLOCK_COEFFS = 64

Y_SHAPE = (Y_BLOCKS, BLOCK_COEFFS)
CB_SHAPE = (C_BLOCKS, BLOCK_COEFFS)
CR_SHAPE = (C_BLOCKS, BLOCK_COEFFS)

PAYLOAD_DTYPE = np.dtype(">i2")
EXPECTED_RAW_BYTES = (Y_BLOCKS + C_BLOCKS + C_BLOCKS) * BLOCK_COEFFS * PAYLOAD_DTYPE.itemsize  # 230400 B


class FrameFormatError(ValueError):
    """Greska validacije ili ostecenja binarnog frejma (nasljedjuje ValueError)."""


@dataclass(frozen=True)
class FrameMetadata:
    """Metapodaci procitani iz zaglavlja kodiranog frejma."""
    width: int
    height: int
    quality: int
    version: int = VERSION


def _validate_channel(arr: np.ndarray, expected_shape: tuple[int, int], name: str) -> np.ndarray:
    if not isinstance(arr, np.ndarray):
        raise TypeError(f"Kanal {name} mora biti numpy.ndarray, dobijeno: {type(arr).__name__}.")
    if arr.dtype != np.int16:
        raise ValueError(f"Kanal {name} mora imati dtype int16, dobijeno: {arr.dtype}.")
    if arr.shape != expected_shape:
        raise ValueError(
            f"Kanal {name} mora imati oblik {expected_shape}, dobijeno: {arr.shape}."
        )
    return np.ascontiguousarray(arr, dtype=PAYLOAD_DTYPE)


def pack_frame(
    y: np.ndarray,
    cb: np.ndarray,
    cr: np.ndarray,
    quality: int,
    *,
    compression_level: int = 6,
) -> bytes:
    """
    Serijalizuje i zlib-kompresuje cik-cak koeficijente Y, Cb i Cr kanala u niz bajtova.
    """
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise TypeError(f"Kvalitet mora biti cijeli broj (int), dobijeno: {type(quality).__name__}.")
    if not (1 <= quality <= 100):
        raise ValueError(f"Kvalitet mora biti u intervalu [1, 100], dobijeno: {quality}.")

    y_be = _validate_channel(y, Y_SHAPE, "Y")
    cb_be = _validate_channel(cb, CB_SHAPE, "Cb")
    cr_be = _validate_channel(cr, CR_SHAPE, "Cr")

    raw_payload = y_be.tobytes() + cb_be.tobytes() + cr_be.tobytes()
    compressed_payload = zlib.compress(raw_payload, level=compression_level)

    header = HEADER_STRUCT.pack(MAGIC, VERSION, EXPECTED_WIDTH, EXPECTED_HEIGHT, quality)
    return header + compressed_payload


def unpack_frame(
    data: bytes | bytearray | memoryview,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, FrameMetadata]:
    """
    Validira zaglavlje, dekompresuje zlib tok uz ogranicenje velicine i vraca (y, cb, cr, metadata).
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError(f"Ulaz data mora biti bytes-like objekat, dobijeno: {type(data).__name__}.")

    view = memoryview(data)
    if len(view) < MIN_FRAME_SIZE:
        raise FrameFormatError(
            f"Frame je prekratak ({len(view)} B < minimalnih {MIN_FRAME_SIZE} B)."
        )

    magic, version, width, height, quality = HEADER_STRUCT.unpack_from(view, 0)

    if magic != MAGIC:
        raise FrameFormatError(f"Neispravan magic potpis: {magic!r} (ocekivano {MAGIC!r}).")
    if version != VERSION:
        raise FrameFormatError(f"Nepodrzana verzija formata: {version} (ocekivano {VERSION}).")
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise FrameFormatError(
            f"Nepodrzane dimenzije frame-a: {width}x{height} (ocekivano {EXPECTED_WIDTH}x{EXPECTED_HEIGHT})."
        )
    if not (1 <= quality <= 100):
        raise FrameFormatError(f"Neispravna vrijednost kvaliteta u zaglavlju: {quality}.")

    compressed_payload = view[HEADER_SIZE:]

    decompressor = zlib.decompressobj()
    try:
        raw_payload = decompressor.decompress(compressed_payload, EXPECTED_RAW_BYTES)
        if decompressor.unconsumed_tail:
            raise FrameFormatError(
                f"Dekompresovani sadrzaj premasuje ocekivanu velicinu od {EXPECTED_RAW_BYTES} B."
            )
        tail = decompressor.flush()
        if tail or not decompressor.eof:
            raise FrameFormatError("Neispravan ili nepotpun zlib tok.")
    except zlib.error as exc:
        raise FrameFormatError("Greska prilikom zlib dekompresije frejma.") from exc

    if len(raw_payload) != EXPECTED_RAW_BYTES:
        raise FrameFormatError(
            f"Neocekivana velicina dekompresovanih podataka: {len(raw_payload)} B (ocekivano {EXPECTED_RAW_BYTES} B)."
        )

    y_bytes = Y_BLOCKS * BLOCK_COEFFS * PAYLOAD_DTYPE.itemsize
    c_bytes = C_BLOCKS * BLOCK_COEFFS * PAYLOAD_DTYPE.itemsize

    y = np.frombuffer(raw_payload, dtype=PAYLOAD_DTYPE, count=Y_BLOCKS * BLOCK_COEFFS, offset=0).reshape(Y_SHAPE)
    cb = np.frombuffer(raw_payload, dtype=PAYLOAD_DTYPE, count=C_BLOCKS * BLOCK_COEFFS, offset=y_bytes).reshape(CB_SHAPE)
    cr = np.frombuffer(
        raw_payload, dtype=PAYLOAD_DTYPE, count=C_BLOCKS * BLOCK_COEFFS, offset=y_bytes + c_bytes
    ).reshape(CR_SHAPE)

    metadata = FrameMetadata(
        width=int(width),
        height=int(height),
        quality=int(quality),
        version=int(version),
    )

    return y.astype(np.int16), cb.astype(np.int16), cr.astype(np.int16), metadata
