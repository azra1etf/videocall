import numpy as np
import pytest

from codec.blocks import merge_blocks, split_into_blocks
from codec.dct import dct2, idct2

TOLERANCE = 1e-9


def test_dc_coefficient_of_constant_block():
    block = np.full((1, 1, 8, 8), 100.0)
    coefficients = dct2(block)
    assert coefficients[0, 0, 0, 0] == pytest.approx(8 * 100.0)
    ac = coefficients.copy()
    ac[0, 0, 0, 0] = 0
    assert np.allclose(ac, 0, atol=TOLERANCE)


def test_dct_is_applied_to_each_block_independently():
    rng = np.random.default_rng(3)
    blocks = rng.integers(0, 256, size=(3, 4, 8, 8)).astype(np.float64)
    coefficients = dct2(blocks)
    single = dct2(blocks[1, 2])
    assert np.allclose(coefficients[1, 2], single, atol=TOLERANCE)


def test_dct_preserves_energy():
    rng = np.random.default_rng(4)
    blocks = rng.integers(0, 256, size=(4, 4, 8, 8)).astype(np.float64)
    coefficients = dct2(blocks)
    assert np.sum(blocks ** 2) == pytest.approx(np.sum(coefficients ** 2))


def test_idct_restores_random_blocks():
    rng = np.random.default_rng(5)
    blocks = rng.integers(0, 256, size=(6, 5, 8, 8)).astype(np.float64)
    restored = idct2(dct2(blocks))
    assert np.allclose(restored, blocks, atol=TOLERANCE)


def test_integer_input_is_accepted():
    rng = np.random.default_rng(6)
    blocks = rng.integers(0, 256, size=(2, 2, 8, 8), dtype=np.uint8)
    assert np.allclose(idct2(dct2(blocks)), blocks, atol=TOLERANCE)


def test_dct_does_not_modify_input():
    rng = np.random.default_rng(7)
    blocks = rng.random((2, 2, 8, 8))
    original = blocks.copy()
    dct2(blocks)
    assert np.array_equal(blocks, original)


@pytest.mark.parametrize("height, width", [(8, 8), (64, 48), (37, 53)])
def test_full_pipeline_restores_channel(height, width):
    rng = np.random.default_rng(8)
    channel = rng.integers(0, 256, size=(height, width), dtype=np.uint8)

    coefficients = dct2(split_into_blocks(channel))
    restored = merge_blocks(idct2(coefficients), height, width)

    assert restored.shape == channel.shape
    assert np.allclose(restored, channel, atol=TOLERANCE)
    assert np.array_equal(np.rint(restored).astype(np.uint8), channel)


@pytest.mark.parametrize("shape", [(7, 8), (4, 4, 8, 7), (8,)])
def test_dct_rejects_invalid_block_shape(shape):
    with pytest.raises(ValueError):
        dct2(np.zeros(shape))
    with pytest.raises(ValueError):
        idct2(np.zeros(shape))
