"""Integrisani JPEG-like encoder i decoder za VDCF frameove."""

from __future__ import annotations

import numpy as np

from codec.blocks import BLOCK_SIZE, merge_blocks, split_into_blocks
from codec.colorspace import rgb_to_ycbcr, subsample_420, upsample_420, ycbcr_to_rgb
from codec.dct import dct2, idct2
from codec.frame_format import EXPECTED_HEIGHT, EXPECTED_WIDTH, pack_frame, unpack_frame
from codec.quantization import dequantize, quantize, scaled_quantization_table
from codec.zigzag import inverse_zigzag, zigzag_scan

_CHROMA_HEIGHT = EXPECTED_HEIGHT // 2
_CHROMA_WIDTH = EXPECTED_WIDTH // 2
_Y_BLOCK_ROWS = EXPECTED_HEIGHT // BLOCK_SIZE
_Y_BLOCK_COLS = EXPECTED_WIDTH // BLOCK_SIZE
_C_BLOCK_ROWS = _CHROMA_HEIGHT // BLOCK_SIZE
_C_BLOCK_COLS = _CHROMA_WIDTH // BLOCK_SIZE


def _validate_rgb(rgb: np.ndarray) -> np.ndarray:
    if not isinstance(rgb, np.ndarray):
        raise TypeError("rgb mora biti numpy.ndarray")
    if rgb.shape != (EXPECTED_HEIGHT, EXPECTED_WIDTH, 3):
        raise ValueError(
            f"rgb mora imati oblik ({EXPECTED_HEIGHT}, {EXPECTED_WIDTH}, 3)"
        )
    if rgb.dtype != np.uint8:
        raise ValueError("rgb mora imati dtype uint8")
    return rgb


def _validate_quality(quality: int) -> int:
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise TypeError("quality mora biti cijeli broj (int)")
    if not 1 <= quality <= 100:
        raise ValueError("quality mora biti u intervalu [1, 100]")
    return quality


def _encode_channel(channel: np.ndarray, component: str, quality: int) -> np.ndarray:
    blocks = split_into_blocks(channel).astype(np.float64, copy=False)
    coefficients = dct2(blocks - 128.0)
    table = scaled_quantization_table(component, quality)
    return zigzag_scan(quantize(coefficients, table))


def _decode_channel(
    coefficients: np.ndarray,
    component: str,
    quality: int,
    block_rows: int,
    block_cols: int,
    height: int,
    width: int,
) -> np.ndarray:
    blocks = inverse_zigzag(coefficients, block_rows, block_cols)
    table = scaled_quantization_table(component, quality)
    reconstructed_blocks = idct2(dequantize(blocks, table)) + 128.0
    return merge_blocks(reconstructed_blocks, height, width)


def encode_frame(rgb: np.ndarray, quality: int = 75) -> bytes:
    """Kodira RGB ``uint8`` frame rezolucije 320 × 240 u VDCF ``bytes``."""
    rgb = _validate_rgb(rgb)
    quality = _validate_quality(quality)

    y, cb, cr = rgb_to_ycbcr(rgb)
    y, cb, cr = subsample_420(y, cb, cr)

    y_coefficients = _encode_channel(y, "Y", quality)
    cb_coefficients = _encode_channel(cb, "C", quality)
    cr_coefficients = _encode_channel(cr, "C", quality)
    return pack_frame(y_coefficients, cb_coefficients, cr_coefficients, quality)


def decode_frame(data: bytes | bytearray | memoryview) -> np.ndarray:
    """Dekodira samostalan VDCF frame u RGB ``uint8`` niz 320 × 240."""
    y_coefficients, cb_coefficients, cr_coefficients, metadata = unpack_frame(data)
    quality = metadata.quality

    y = _decode_channel(
        y_coefficients,
        "Y",
        quality,
        _Y_BLOCK_ROWS,
        _Y_BLOCK_COLS,
        EXPECTED_HEIGHT,
        EXPECTED_WIDTH,
    )
    cb = _decode_channel(
        cb_coefficients,
        "C",
        quality,
        _C_BLOCK_ROWS,
        _C_BLOCK_COLS,
        _CHROMA_HEIGHT,
        _CHROMA_WIDTH,
    )
    cr = _decode_channel(
        cr_coefficients,
        "C",
        quality,
        _C_BLOCK_ROWS,
        _C_BLOCK_COLS,
        _CHROMA_HEIGHT,
        _CHROMA_WIDTH,
    )
    y, cb, cr = upsample_420(y, cb, cr)
    return ycbcr_to_rgb(y, cb, cr)
