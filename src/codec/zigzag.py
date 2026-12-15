"""Normativno zigzag skeniranje kvantizovanih blokova 8 × 8."""

from __future__ import annotations

import numpy as np

BLOCK_SIZE = 8
COEFFICIENTS_PER_BLOCK = BLOCK_SIZE * BLOCK_SIZE

# C-order ravni indeksi koordinata normativno definisanih u PB-13.
ZIGZAG_FLAT_INDICES = np.array(
    [
        0, 1, 8, 16, 9, 2, 3, 10,
        17, 24, 32, 25, 18, 11, 4, 5,
        12, 19, 26, 33, 40, 48, 41, 34,
        27, 20, 13, 6, 7, 14, 21, 28,
        35, 42, 49, 56, 57, 50, 43, 36,
        29, 22, 15, 23, 30, 37, 44, 51,
        58, 59, 52, 45, 38, 31, 39, 46,
        53, 60, 61, 54, 47, 55, 62, 63,
    ],
    dtype=np.intp,
)


def _validate_blocks(blocks: np.ndarray) -> np.ndarray:
    if not isinstance(blocks, np.ndarray):
        raise TypeError("blokovi moraju biti numpy.ndarray")
    if blocks.ndim < 2 or blocks.shape[-2:] != (BLOCK_SIZE, BLOCK_SIZE):
        raise ValueError("blokovi moraju imati oblik (..., 8, 8)")
    if blocks.dtype != np.int16:
        raise TypeError("blokovi moraju imati dtype int16")
    return blocks


def _validate_coefficients(
    coefficients: np.ndarray, block_rows: int, block_cols: int
) -> tuple[np.ndarray, int, int]:
    if not isinstance(coefficients, np.ndarray):
        raise TypeError("koeficijenti moraju biti numpy.ndarray")
    if coefficients.ndim != 2 or coefficients.shape[1:] != (COEFFICIENTS_PER_BLOCK,):
        raise ValueError("koeficijenti moraju imati oblik (N, 64)")
    if coefficients.dtype != np.int16:
        raise TypeError("koeficijenti moraju imati dtype int16")
    if isinstance(block_rows, bool) or not isinstance(block_rows, int):
        raise TypeError("block_rows mora biti cijeli broj")
    if isinstance(block_cols, bool) or not isinstance(block_cols, int):
        raise TypeError("block_cols mora biti cijeli broj")
    if block_rows <= 0 or block_cols <= 0:
        raise ValueError("block_rows i block_cols moraju biti pozitivni")
    if coefficients.shape[0] != block_rows * block_cols:
        raise ValueError("broj koeficijenata ne odgovara broju redova i kolona blokova")
    return coefficients, block_rows, block_cols


def zigzag_scan(blocks: np.ndarray) -> np.ndarray:
    """Pretvara ``(..., 8, 8)`` int16 blokove u ``(N, 64)`` zigzag niz.

    Vodeće dimenzije predstavljaju redove i kolone blokova te se ravnaju
    C-redoslijedom, odnosno po redovima blokova pa po kolonama blokova.
    """
    blocks = _validate_blocks(blocks)
    flattened_blocks = blocks.reshape(-1, COEFFICIENTS_PER_BLOCK)
    return flattened_blocks[:, ZIGZAG_FLAT_INDICES]


def inverse_zigzag(
    coefficients: np.ndarray, block_rows: int, block_cols: int
) -> np.ndarray:
    """Vraća ``(block_rows, block_cols, 8, 8)`` int16 blokove iz zigzaga."""
    coefficients, block_rows, block_cols = _validate_coefficients(
        coefficients, block_rows, block_cols
    )
    flattened_blocks = np.empty_like(coefficients)
    flattened_blocks[:, ZIGZAG_FLAT_INDICES] = coefficients
    return flattened_blocks.reshape(block_rows, block_cols, BLOCK_SIZE, BLOCK_SIZE)
