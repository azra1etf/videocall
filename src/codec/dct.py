"""Dvodimenzionalna DCT i inverzna DCT nad blokovima 8 × 8."""

import numpy as np
from scipy.fft import dct, idct

from codec.blocks import BLOCK_SIZE

_NORM = "ortho"


def _check_blocks(blocks: np.ndarray) -> None:
    if blocks.ndim < 2 or blocks.shape[-2:] != (BLOCK_SIZE, BLOCK_SIZE):
        raise ValueError("blokovi moraju imati oblik (..., 8, 8)")


def dct2(blocks: np.ndarray) -> np.ndarray:
    """DCT-II svih blokova odjednom, po redovima i zatim po kolonama."""
    _check_blocks(blocks)
    blocks = blocks.astype(np.float64, copy=False)
    return dct(dct(blocks, axis=-1, norm=_NORM), axis=-2, norm=_NORM)


def idct2(coefficients: np.ndarray) -> np.ndarray:
    """Inverzna DCT svih blokova odjednom."""
    _check_blocks(coefficients)
    coefficients = coefficients.astype(np.float64, copy=False)
    return idct(idct(coefficients, axis=-2, norm=_NORM), axis=-1, norm=_NORM)
