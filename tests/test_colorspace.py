import numpy as np
import pytest

from codec.colorspace import (
    rgb_to_ycbcr,
    ycbcr_to_rgb,
    subsample_420,
    upsample_420,
)


@pytest.mark.parametrize("color", [
    [0, 0, 0],
    [255, 255, 255],
    [255, 0, 0],
    [0, 255, 0],
    [0, 0, 255],
    [100, 150, 200],
])
def test_rgb_roundtrip(color):
    rgb = np.full((240, 320, 3), color, dtype=np.uint8)

    y, cb, cr = rgb_to_ycbcr(rgb)

    for channel in (y, cb, cr):
        assert channel.shape == (240, 320)
        assert channel.dtype == np.float32

    reconstructed = ycbcr_to_rgb(y, cb, cr)

    assert reconstructed.shape == rgb.shape
    assert reconstructed.dtype == np.uint8

    error = np.abs(
        rgb.astype(np.int16) - reconstructed.astype(np.int16)
    )

    assert np.max(error) <= 1


def test_bt601_values():
    rgb = np.array([[
        [0, 0, 0],
        [255, 255, 255],
        [255, 0, 0],
        [0, 255, 0],
        [0, 0, 255],
    ]], dtype=np.uint8)

    y, cb, cr = rgb_to_ycbcr(rgb)

    np.testing.assert_allclose(
        y, [[0, 255, 76.245, 149.685, 29.07]], atol=0.001
    )
    np.testing.assert_allclose(
        cb, [[128, 128, 84.972, 43.528, 255.5]], atol=0.001
    )
    np.testing.assert_allclose(
        cr, [[128, 128, 255.5, 21.235, 107.265]], atol=0.001
    )


def test_subsample_shapes():
    rgb = np.zeros((240, 320, 3), dtype=np.uint8)
    y, cb, cr = rgb_to_ycbcr(rgb)

    y_sub, cb_sub, cr_sub = subsample_420(y, cb, cr)

    assert y_sub.shape == (240, 320)
    assert cb_sub.shape == (120, 160)
    assert cr_sub.shape == (120, 160)

    np.testing.assert_array_equal(y_sub, y)


def test_subsample_average():
    y = np.zeros((2, 2), dtype=np.float32)

    cb = np.array([
        [20, 40],
        [60, 80],
    ], dtype=np.float32)

    cr = np.array([
        [100, 120],
        [140, 160],
    ], dtype=np.float32)

    y_sub, cb_sub, cr_sub = subsample_420(y, cb, cr)

    np.testing.assert_array_equal(y_sub, y)
    np.testing.assert_allclose(cb_sub, [[50]])
    np.testing.assert_allclose(cr_sub, [[130]])


def test_upsample_shapes():
    y = np.zeros((240, 320), dtype=np.float32)
    cb = np.zeros((120, 160), dtype=np.float32)
    cr = np.zeros((120, 160), dtype=np.float32)

    y_up, cb_up, cr_up = upsample_420(y, cb, cr)

    assert y_up.shape == (240, 320)
    assert cb_up.shape == (240, 320)
    assert cr_up.shape == (240, 320)

    np.testing.assert_array_equal(y_up, y)


def test_upsample_values():
    y = np.zeros((4, 4), dtype=np.float32)

    cb = np.array([
        [50, 90],
        [130, 170],
    ], dtype=np.float32)

    cr = cb + 10

    _, cb_up, cr_up = upsample_420(y, cb, cr)

    expected = np.array([
        [50, 50, 90, 90],
        [50, 50, 90, 90],
        [130, 130, 170, 170],
        [130, 130, 170, 170],
    ], dtype=np.float32)

    np.testing.assert_array_equal(cb_up, expected)
    np.testing.assert_array_equal(cr_up, expected + 10)


def test_420_is_lossy():
    rgb = np.array([
        [[255, 0, 0], [0, 255, 0]],
        [[0, 0, 255], [255, 255, 255]],
    ], dtype=np.uint8)

    y, cb, cr = rgb_to_ycbcr(rgb)

    y_sub, cb_sub, cr_sub = subsample_420(y, cb, cr)
    y_up, cb_up, cr_up = upsample_420(y_sub, cb_sub, cr_sub)

    reconstructed = ycbcr_to_rgb(y_up, cb_up, cr_up)

    assert reconstructed.shape == rgb.shape
    assert reconstructed.dtype == np.uint8
    assert not np.array_equal(rgb, reconstructed)