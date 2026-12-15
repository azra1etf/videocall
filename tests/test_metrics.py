import math

import numpy as np
import pytest

from codec.metrics import mse, psnr, psnr_from_mse


def test_identical_images_have_zero_mse_and_infinite_psnr():
    rng = np.random.default_rng(10)
    image = rng.integers(0, 256, size=(240, 320, 3), dtype=np.uint8)

    assert mse(image, image.copy()) == 0.0
    assert psnr(image, image.copy()) == math.inf


def test_known_mse_and_psnr_values():
    original = np.full((240, 320, 3), 100, dtype=np.uint8)
    reconstructed = np.full((240, 320, 3), 110, dtype=np.uint8)

    expected_mse = 100.0
    expected_psnr = 10.0 * math.log10((255.0 ** 2) / expected_mse)

    assert mse(original, reconstructed) == pytest.approx(expected_mse)
    assert psnr(original, reconstructed) == pytest.approx(expected_psnr)


def test_uint8_difference_does_not_overflow():
    original = np.zeros((8, 8, 3), dtype=np.uint8)
    reconstructed = np.full((8, 8, 3), 255, dtype=np.uint8)

    assert mse(original, reconstructed) == pytest.approx(255.0 ** 2)
    assert psnr(original, reconstructed) == pytest.approx(0.0)


def test_mse_and_psnr_are_symmetric():
    rng = np.random.default_rng(11)
    a = rng.integers(0, 256, size=(64, 64, 3), dtype=np.uint8)
    b = rng.integers(0, 256, size=(64, 64, 3), dtype=np.uint8)

    assert mse(a, b) == pytest.approx(mse(b, a))
    assert psnr(a, b) == pytest.approx(psnr(b, a))


def test_larger_distortion_produces_higher_mse_and_lower_psnr():
    base = np.full((240, 320, 3), 120, dtype=np.uint8)
    small_error = np.full((240, 320, 3), 122, dtype=np.uint8)
    large_error = np.full((240, 320, 3), 140, dtype=np.uint8)

    assert mse(base, small_error) < mse(base, large_error)
    assert psnr(base, small_error) > psnr(base, large_error)


def test_psnr_supports_2d_grayscale_and_custom_max_value():
    a = np.zeros((16, 16), dtype=np.float32)
    b = np.full((16, 16), 0.1, dtype=np.float32)

    assert mse(a, b) == pytest.approx(0.01, rel=1e-5)
    assert psnr(a, b, max_value=1.0) == pytest.approx(20.0, rel=1e-5)


def test_psnr_from_mse_handles_zero_and_positive_values():
    assert psnr_from_mse(0.0) == math.inf
    assert psnr_from_mse(1.0) == pytest.approx(10.0 * math.log10(255.0 ** 2))


@pytest.mark.parametrize("shape_a, shape_b", [
    ((240, 320, 3), (240, 320, 1)),
    ((240, 320, 3), (120, 160, 3)),
    ((8, 8), (8, 9)),
])
def test_mismatched_shapes_raise_value_error(shape_a, shape_b):
    a = np.zeros(shape_a, dtype=np.uint8)
    b = np.zeros(shape_b, dtype=np.uint8)

    with pytest.raises(ValueError):
        mse(a, b)
    with pytest.raises(ValueError):
        psnr(a, b)


def test_empty_arrays_raise_value_error():
    empty = np.zeros((0, 0, 3), dtype=np.uint8)

    with pytest.raises(ValueError):
        mse(empty, empty)
    with pytest.raises(ValueError):
        psnr(empty, empty)


@pytest.mark.parametrize("bad_max", [0, -1, -255.0, math.nan, math.inf, True])
def test_invalid_max_value_raises_value_error(bad_max):
    image = np.zeros((8, 8, 3), dtype=np.uint8)

    with pytest.raises(ValueError):
        psnr(image, image, max_value=bad_max)
    with pytest.raises(ValueError):
        psnr_from_mse(1.0, max_value=bad_max)


@pytest.mark.parametrize("bad_mse", [-0.1, math.nan, math.inf, False])
def test_invalid_mse_value_raises_value_error(bad_mse):
    with pytest.raises(ValueError):
        psnr_from_mse(bad_mse)


def test_non_finite_image_values_raise_value_error():
    a = np.zeros((8, 8), dtype=np.float64)
    b = np.zeros((8, 8), dtype=np.float64)
    b[0, 0] = np.nan

    with pytest.raises(ValueError):
        mse(a, b)