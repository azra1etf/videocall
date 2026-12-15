"""Metrike za procjenu kvaliteta rekonstruisane slike (MSE i PSNR)."""

import math

import numpy as np

DEFAULT_MAX_PIXEL_VALUE = 255.0


def _validate_max_value(max_value: float) -> float:
    if isinstance(max_value, bool) or not isinstance(max_value, (int, float)):
        raise ValueError("max_value mora biti pozitivan broj")
    value = float(max_value)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("max_value mora biti konačan pozitivan broj")
    return value


def mse(original: np.ndarray, reconstructed: np.ndarray) -> float:
    """Računa srednju kvadratnu grešku (MSE) između originalne i rekonstruisane slike.

    Računanje se izvodi vektorski u ``float64`` preciznosti kako bi se
    izbjeglo prekoračenje za ``uint8`` nizove.
    """
    orig = np.asarray(original, dtype=np.float64)
    recon = np.asarray(reconstructed, dtype=np.float64)

    if orig.shape != recon.shape:
        raise ValueError(
            f"dimenzije slika se ne podudaraju: {orig.shape} != {recon.shape}"
        )
    if orig.size == 0:
        raise ValueError("slike ne smiju biti prazne")
    if not (np.all(np.isfinite(orig)) and np.all(np.isfinite(recon))):
        raise ValueError("slike ne smiju sadržavati NaN ili beskonačne vrijednosti")

    diff = orig - recon
    return float(np.mean(diff * diff))


def psnr_from_mse(mse_value: float, max_value: float = DEFAULT_MAX_PIXEL_VALUE) -> float:
    """Računa PSNR u decibelima (dB) na osnovu već izračunate MSE vrijednosti.

    Ako je ``mse_value == 0``, vraća ``math.inf``.
    """
    peak = _validate_max_value(max_value)
    if isinstance(mse_value, bool) or not isinstance(mse_value, (int, float)):
        raise ValueError("mse_value mora biti nenegativan broj")
    mse_float = float(mse_value)
    if not math.isfinite(mse_float) or mse_float < 0.0:
        raise ValueError("mse_value mora biti konačan nenegativan broj")

    if mse_float == 0.0:
        return math.inf

    return float(10.0 * math.log10((peak * peak) / mse_float))


def psnr(
    original: np.ndarray,
    reconstructed: np.ndarray,
    max_value: float = DEFAULT_MAX_PIXEL_VALUE,
) -> float:
    """Računa vršni odnos signal–šum (PSNR) u decibelima (dB).

    Za identične slike (``MSE == 0``) vraća ``math.inf``.
    """
    peak = _validate_max_value(max_value)
    mse_value = mse(original, reconstructed)
    return psnr_from_mse(mse_value, max_value=peak)