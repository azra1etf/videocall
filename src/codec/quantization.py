"""JPEG-like kvantizacija DCT koeficijenata."""

from __future__ import annotations

import numpy as np

BLOCK_SIZE = 8
DEFAULT_QUALITY = 75
_INT16_INFO = np.iinfo(np.int16)


LUMINANCE_QUANTIZATION_TABLE = np.array(
    [
        [16, 11, 10, 16, 24, 40, 51, 61],
        [12, 12, 14, 19, 26, 58, 60, 55],
        [14, 13, 16, 24, 40, 57, 69, 56],
        [14, 17, 22, 29, 51, 87, 80, 62],
        [18, 22, 37, 56, 68, 109, 103, 77],
        [24, 35, 55, 64, 81, 104, 113, 92],
        [49, 64, 78, 87, 103, 121, 120, 101],
        [72, 92, 95, 98, 112, 100, 103, 99],
    ],
    dtype=np.int16,
)

CHROMINANCE_QUANTIZATION_TABLE = np.array(
    [
        [17, 18, 24, 47, 99, 99, 99, 99],
        [18, 21, 26, 66, 99, 99, 99, 99],
        [24, 26, 56, 99, 99, 99, 99, 99],
        [47, 66, 99, 99, 99, 99, 99, 99],
        [99, 99, 99, 99, 99, 99, 99, 99],
        [99, 99, 99, 99, 99, 99, 99, 99],
        [99, 99, 99, 99, 99, 99, 99, 99],
        [99, 99, 99, 99, 99, 99, 99, 99],
    ],
    dtype=np.int16,
)

# Osnovne tabele su konstante specifikacije; skaliranje uvijek vraća novu tabelu.
LUMINANCE_QUANTIZATION_TABLE.setflags(write=False)
CHROMINANCE_QUANTIZATION_TABLE.setflags(write=False)


def _validate_quality(quality: int) -> int:
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise TypeError("quality mora biti cijeli broj (int)")
    if not 1 <= quality <= 100:
        raise ValueError("quality mora biti u intervalu [1, 100]")
    return quality


def _validate_table(table: np.ndarray) -> np.ndarray:
    if not isinstance(table, np.ndarray):
        raise TypeError("kvantizaciona tabela mora biti numpy.ndarray")
    if table.shape != (BLOCK_SIZE, BLOCK_SIZE):
        raise ValueError("kvantizaciona tabela mora imati oblik (8, 8)")
    if table.dtype == np.bool_ or not np.issubdtype(table.dtype, np.integer):
        raise TypeError("kvantizaciona tabela mora imati cjelobrojni dtype")
    if np.any(table < 1) or np.any(table > 255):
        raise ValueError("vrijednosti kvantizacione tabele moraju biti u intervalu [1, 255]")
    return table


def _validate_block_array(array: np.ndarray, *, name: str, dtype: np.dtype) -> np.ndarray:
    if not isinstance(array, np.ndarray):
        raise TypeError(f"{name} moraju biti numpy.ndarray")
    if array.ndim < 2 or array.shape[-2:] != (BLOCK_SIZE, BLOCK_SIZE):
        raise ValueError(f"{name} moraju imati oblik (..., 8, 8)")
    if dtype == np.float64:
        if array.dtype == np.bool_ or not np.issubdtype(array.dtype, np.floating):
            raise TypeError(f"{name} moraju imati floating-point dtype")
        if not np.all(np.isfinite(array)):
            raise ValueError(f"{name} ne smiju sadržavati NaN ili beskonačne vrijednosti")
    elif array.dtype != np.int16:
        raise TypeError(f"{name} moraju imati dtype int16")
    return array


def scaled_quantization_table(component: str, quality: int = DEFAULT_QUALITY) -> np.ndarray:
    """Vraća JPEG-like tabelu za ``component`` skaliranu prema ``quality``.

    ``component`` je ``"Y"`` za luminanciju ili ``"C"`` za Cb i Cr.
    Rezultat je nova ``int16`` tabela oblika ``(8, 8)`` s vrijednostima [1, 255].
    """
    if not isinstance(component, str):
        raise TypeError("component mora biti string 'Y' ili 'C'")
    if component not in {"Y", "C"}:
        raise ValueError("component mora biti 'Y' ili 'C'")
    quality = _validate_quality(quality)

    base = (
        LUMINANCE_QUANTIZATION_TABLE
        if component == "Y"
        else CHROMINANCE_QUANTIZATION_TABLE
    )
    scale = 5000 / quality if quality < 50 else 200 - 2 * quality
    scaled = np.floor((base.astype(np.float64) * scale + 50) / 100)
    return np.clip(scaled, 1, 255).astype(np.int16)


def quantize(coefficients: np.ndarray, table: np.ndarray) -> np.ndarray:
    """Kvantizuje DCT koeficijente i vraća ``int16`` niz istog oblika."""
    coefficients = _validate_block_array(
        coefficients, name="DCT koeficijenti", dtype=np.float64
    )
    table = _validate_table(table)

    rounded = np.rint(coefficients / table.astype(np.float64))
    if not np.all(np.isfinite(rounded)):
        raise ValueError("kvantizovani koeficijenti moraju biti konačni")
    if np.any(rounded < _INT16_INFO.min) or np.any(rounded > _INT16_INFO.max):
        raise OverflowError("kvantizovani koeficijenti ne staju u int16")
    return rounded.astype(np.int16)


def dequantize(coefficients: np.ndarray, table: np.ndarray) -> np.ndarray:
    """Dekvantizuje ``int16`` koeficijente u ``float64`` niz istog oblika."""
    coefficients = _validate_block_array(
        coefficients, name="kvantizovani koeficijenti", dtype=np.int16
    )
    table = _validate_table(table)
    return coefficients.astype(np.float64) * table.astype(np.float64)
