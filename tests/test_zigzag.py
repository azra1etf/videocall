import numpy as np
import pytest

from codec.frame_format import pack_frame, unpack_frame
from codec.quantization import dequantize, quantize, scaled_quantization_table
from codec.zigzag import (
    ZIGZAG_FLAT_INDICES,
    inverse_zigzag,
    zigzag_scan,
)


EXPECTED_FLAT_INDICES = np.array(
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


def test_normative_zigzag_order_for_row_major_block():
    block = np.arange(64, dtype=np.int16).reshape(8, 8)

    scanned = zigzag_scan(block)

    assert scanned.shape == (1, 64)
    assert scanned.dtype == np.int16
    np.testing.assert_array_equal(scanned[0], EXPECTED_FLAT_INDICES)
    np.testing.assert_array_equal(ZIGZAG_FLAT_INDICES, EXPECTED_FLAT_INDICES)
    assert len(np.unique(ZIGZAG_FLAT_INDICES)) == 64
    np.testing.assert_array_equal(np.sort(ZIGZAG_FLAT_INDICES), np.arange(64))


def test_inverse_zigzag_reconstructs_known_block_layout():
    coefficients = EXPECTED_FLAT_INDICES.astype(np.int16)[None, :]

    blocks = inverse_zigzag(coefficients, 1, 1)

    assert blocks.shape == (1, 1, 8, 8)
    assert blocks.dtype == np.int16
    np.testing.assert_array_equal(blocks[0, 0], np.arange(64, dtype=np.int16).reshape(8, 8))


def test_zigzag_and_inverse_zigzag_are_reversible_and_preserve_int16_boundaries():
    blocks = np.arange(-32, 32, dtype=np.int16).reshape(1, 1, 8, 8)
    blocks[0, 0, 0, 0] = np.iinfo(np.int16).min
    blocks[0, 0, 7, 7] = np.iinfo(np.int16).max

    scanned = zigzag_scan(blocks)
    restored = inverse_zigzag(scanned, 1, 1)

    assert scanned.dtype == blocks.dtype
    assert restored.dtype == blocks.dtype
    np.testing.assert_array_equal(restored, blocks)
    np.testing.assert_array_equal(zigzag_scan(restored), scanned)


def test_zigzag_preserves_row_major_order_of_multiple_blocks():
    offsets = np.arange(2, dtype=np.int16)[:, None] * 1000 + np.arange(3, dtype=np.int16) * 100
    blocks = offsets[:, :, None, None] + np.arange(64, dtype=np.int16).reshape(8, 8)

    scanned = zigzag_scan(blocks)

    assert scanned.shape == (6, 64)
    expected = blocks.reshape(6, 64)[:, EXPECTED_FLAT_INDICES]
    np.testing.assert_array_equal(scanned, expected)
    np.testing.assert_array_equal(inverse_zigzag(scanned, 2, 3), blocks)


@pytest.mark.parametrize(
    ("shape", "expected_shape", "rows", "cols"),
    [
        ((5, 8, 8), (5, 64), 1, 5),
        ((30, 40, 8, 8), (1200, 64), 30, 40),
        ((15, 20, 8, 8), (300, 64), 15, 20),
    ],
)
def test_zigzag_supports_contract_block_shapes(shape, expected_shape, rows, cols):
    blocks = (np.arange(np.prod(shape), dtype=np.int32) % 2048).astype(np.int16).reshape(shape)

    scanned = zigzag_scan(blocks)

    assert scanned.shape == expected_shape
    assert scanned.dtype == np.int16
    expected_blocks = blocks.reshape(rows, cols, 8, 8)
    np.testing.assert_array_equal(inverse_zigzag(scanned, rows, cols), expected_blocks)


@pytest.mark.parametrize(
    "blocks",
    [
        np.zeros((8, 7), dtype=np.int16),
        np.zeros((8,), dtype=np.int16),
        np.zeros((8, 8), dtype=np.float64),
        np.zeros((8, 8), dtype=np.uint8),
        [[0] * 8 for _ in range(8)],
    ],
)
def test_zigzag_rejects_invalid_blocks(blocks):
    with pytest.raises((TypeError, ValueError)):
        zigzag_scan(blocks)


@pytest.mark.parametrize(
    ("coefficients", "rows", "cols"),
    [
        (np.zeros((1, 63), dtype=np.int16), 1, 1),
        (np.zeros((1, 65), dtype=np.int16), 1, 1),
        (np.zeros((2, 64), dtype=np.int16), 1, 1),
        (np.zeros((1, 64), dtype=np.float64), 1, 1),
        (np.zeros((1, 64), dtype=np.int16), 0, 1),
        (np.zeros((1, 64), dtype=np.int16), 1, 0),
        (np.zeros((1, 64), dtype=np.int16), True, 1),
        (np.zeros((1, 64), dtype=np.int16), 1, "1"),
    ],
)
def test_inverse_zigzag_rejects_invalid_contracts(coefficients, rows, cols):
    with pytest.raises((TypeError, ValueError)):
        inverse_zigzag(coefficients, rows, cols)


def test_quantization_zigzag_and_frame_format_are_compatible():
    y_dct = np.linspace(-2048, 2047, num=30 * 40 * 64, dtype=np.float64).reshape(30, 40, 8, 8)
    cb_dct = np.linspace(-1024, 1023, num=15 * 20 * 64, dtype=np.float64).reshape(15, 20, 8, 8)
    cr_dct = -cb_dct

    y_quantized = quantize(y_dct, scaled_quantization_table("Y", 75))
    cb_quantized = quantize(cb_dct, scaled_quantization_table("C", 75))
    cr_quantized = quantize(cr_dct, scaled_quantization_table("C", 75))
    y_zigzag = zigzag_scan(y_quantized)
    cb_zigzag = zigzag_scan(cb_quantized)
    cr_zigzag = zigzag_scan(cr_quantized)

    packed = pack_frame(y_zigzag, cb_zigzag, cr_zigzag, quality=75)
    y_out, cb_out, cr_out, metadata = unpack_frame(packed)

    assert y_zigzag.shape == (1200, 64)
    assert cb_zigzag.shape == cr_zigzag.shape == (300, 64)
    assert y_zigzag.dtype == cb_zigzag.dtype == cr_zigzag.dtype == np.int16
    assert metadata.quality == 75
    np.testing.assert_array_equal(y_out, y_zigzag)
    np.testing.assert_array_equal(cb_out, cb_zigzag)
    np.testing.assert_array_equal(cr_out, cr_zigzag)

    y_blocks = inverse_zigzag(y_out, 30, 40)
    cb_blocks = inverse_zigzag(cb_out, 15, 20)
    cr_blocks = inverse_zigzag(cr_out, 15, 20)
    np.testing.assert_array_equal(y_blocks, y_quantized)
    np.testing.assert_array_equal(cb_blocks, cb_quantized)
    np.testing.assert_array_equal(cr_blocks, cr_quantized)

    assert dequantize(y_blocks, scaled_quantization_table("Y", metadata.quality)).dtype == np.float64
    assert dequantize(cb_blocks, scaled_quantization_table("C", metadata.quality)).shape == (15, 20, 8, 8)
