"""Testovi kvaliteta rekonstruisane slike (PSNR) za vlastiti video codec."""

import importlib
from pathlib import Path

import cv2
import numpy as np
import pytest

from codec.frame_format import VERSION, unpack_frame
from codec.metrics import mse, psnr

FRAME_HEIGHT = 240
FRAME_WIDTH = 320

# Najmanje tri faktora kvaliteta s definisanim pragovima PSNR-a (u dB)
QUALITY_THRESHOLDS_DB = {
    20: 25.0,
    50: 30.0,
    85: 34.0,
}


def _make_smooth_gradient() -> np.ndarray:
    y = np.linspace(0, 255, FRAME_HEIGHT, dtype=np.float64)[:, None]
    x = np.linspace(0, 255, FRAME_WIDTH, dtype=np.float64)[None, :]
    r = np.broadcast_to(x, (FRAME_HEIGHT, FRAME_WIDTH))
    g = np.broadcast_to(y, (FRAME_HEIGHT, FRAME_WIDTH))
    b = 0.5 * (255.0 - x) + 0.5 * y
    return np.rint(np.stack((r, g, b), axis=-1)).astype(np.uint8)


def _make_geometric_scene() -> np.ndarray:
    image = np.full((FRAME_HEIGHT, FRAME_WIDTH, 3), [35, 55, 85], dtype=np.uint8)
    image[30:130, 40:160] = [210, 180, 60]
    image[90:210, 140:280] = [60, 175, 130]

    yy, xx = np.ogrid[:FRAME_HEIGHT, :FRAME_WIDTH]
    circle = (yy - 120) ** 2 + (xx - 160) ** 2 <= 48 ** 2
    image[circle] = [205, 80, 90]
    return image


def _make_natural_like_waves() -> np.ndarray:
    yy, xx = np.mgrid[:FRAME_HEIGHT, :FRAME_WIDTH]
    r = 128 + 70 * np.sin(xx / 24.0) * np.cos(yy / 30.0)
    g = 128 + 65 * np.sin((xx + yy) / 28.0)
    b = 128 + 60 * np.cos(xx / 19.0 - yy / 25.0)
    rgb = np.stack((r, g, b), axis=-1)
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def _make_color_bars() -> np.ndarray:
    bars = [
        [235, 235, 235],
        [235, 235, 16],
        [16, 235, 235],
        [16, 235, 16],
        [235, 16, 235],
        [235, 16, 16],
        [16, 16, 235],
        [16, 16, 16],
    ]
    image = np.zeros((FRAME_HEIGHT, FRAME_WIDTH, 3), dtype=np.uint8)
    bar_width = FRAME_WIDTH // len(bars)
    for idx, color in enumerate(bars):
        image[:, idx * bar_width:(idx + 1) * bar_width] = color
    return image


REFERENCE_IMAGES = {
    "smooth_gradient": _make_smooth_gradient(),
    "geometric_scene": _make_geometric_scene(),
    "natural_like_waves": _make_natural_like_waves(),
    "color_bars": _make_color_bars(),
}

NATURAL_REFERENCE_IMAGE = Path(__file__).parent / "fixtures" / "reference_image.png"


def _resolve_codec():
    """Pronalazi funkcije kodiranja i dekodiranja nakon spajanja PB-18."""
    candidates = [
        ("codec", "encode_frame", "decode_frame"),
        ("codec", "encode", "decode"),
        ("codec.codec", "encode_frame", "decode_frame"),
        ("codec.codec", "encode", "decode"),
        ("codec.frame", "encode_frame", "decode_frame"),
        ("codec.frame", "encode", "decode"),
    ]
    for module_name, enc_name, dec_name in candidates:
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
        encoder = getattr(module, enc_name, None)
        decoder = getattr(module, dec_name, None)
        if callable(encoder) and callable(decoder):
            return encoder, decoder

    pytest.skip("Integrisani video codec (PB-18) još nije dostupan u paketu codec.")


@pytest.mark.parametrize("image_name", sorted(REFERENCE_IMAGES))
@pytest.mark.parametrize("quality, min_psnr_db", sorted(QUALITY_THRESHOLDS_DB.items()))
def test_codec_meets_psnr_threshold_on_reference_images(image_name, quality, min_psnr_db):
    encode_fn, decode_fn = _resolve_codec()
    original = REFERENCE_IMAGES[image_name]

    encoded = encode_fn(original, quality=quality)
    reconstructed = decode_fn(encoded)

    assert reconstructed.shape == original.shape
    assert reconstructed.dtype == np.uint8

    measured_mse = mse(original, reconstructed)
    measured_psnr = psnr(original, reconstructed)

    assert measured_mse >= 0.0
    assert measured_psnr >= min_psnr_db, (
        f"PSNR za '{image_name}' pri kvalitetu {quality} je {measured_psnr:.2f} dB "
        f"(očekivano >= {min_psnr_db:.2f} dB)"
    )


@pytest.mark.parametrize("image_name", sorted(REFERENCE_IMAGES))
def test_higher_quality_factor_improves_or_preserves_psnr(image_name):
    encode_fn, decode_fn = _resolve_codec()
    original = REFERENCE_IMAGES[image_name]

    qualities = sorted(QUALITY_THRESHOLDS_DB)
    psnr_values = []
    for quality in qualities:
        reconstructed = decode_fn(encode_fn(original, quality=quality))
        psnr_values.append(psnr(original, reconstructed))

    assert psnr_values[0] <= psnr_values[1] <= psnr_values[2]
    assert psnr_values[-1] > psnr_values[0]


@pytest.mark.parametrize("quality", [20, 50, 75, 90])
def test_codec_handles_natural_reference_image(quality):
    bgr = cv2.imread(str(NATURAL_REFERENCE_IMAGE), cv2.IMREAD_COLOR)
    assert bgr is not None
    original = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    assert original.shape == (FRAME_HEIGHT, FRAME_WIDTH, 3)
    assert original.dtype == np.uint8

    encode_fn, decode_fn = _resolve_codec()
    encoded = encode_fn(original, quality=quality)
    reconstructed = decode_fn(encoded)
    _, _, _, metadata = unpack_frame(encoded)

    assert reconstructed.shape == original.shape
    assert reconstructed.dtype == np.uint8
    assert len(encoded) > 10
    assert metadata.version == VERSION
    assert (metadata.width, metadata.height, metadata.quality) == (FRAME_WIDTH, FRAME_HEIGHT, quality)
    assert mse(original, reconstructed) >= 0.0
    assert np.isfinite(psnr(original, reconstructed))
