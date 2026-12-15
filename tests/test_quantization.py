import numpy as np
import pytest

from codec.dct import dct2, idct2
from codec.quantization import (
    CHROMINANCE_QUANTIZATION_TABLE,
    DEFAULT_QUALITY,
    LUMINANCE_QUANTIZATION_TABLE,
    dequantize,
    quantize,
    scaled_quantization_table,
)


def test_base_tables_match_specification_and_are_distinct():
    assert LUMINANCE_QUANTIZATION_TABLE.shape == (8, 8)
    assert CHROMINANCE_QUANTIZATION_TABLE.shape == (8, 8)
    assert LUMINANCE_QUANTIZATION_TABLE.dtype == np.int16
    assert CHROMINANCE_QUANTIZATION_TABLE.dtype == np.int16
    assert LUMINANCE_QUANTIZATION_TABLE[0, 0] == 16
    assert LUMINANCE_QUANTIZATION_TABLE[4, 5] == 109
    assert LUMINANCE_QUANTIZATION_TABLE[7, 7] == 99
    assert CHROMINANCE_QUANTIZATION_TABLE[0, 0] == 17
    assert CHROMINANCE_QUANTIZATION_TABLE[1, 3] == 66
    assert CHROMINANCE_QUANTIZATION_TABLE[7, 7] == 99
    assert not np.array_equal(LUMINANCE_QUANTIZATION_TABLE, CHROMINANCE_QUANTIZATION_TABLE)
    assert np.all((1 <= LUMINANCE_QUANTIZATION_TABLE) & (LUMINANCE_QUANTIZATION_TABLE <= 255))
    assert np.all((1 <= CHROMINANCE_QUANTIZATION_TABLE) & (CHROMINANCE_QUANTIZATION_TABLE <= 255))


@pytest.mark.parametrize(
    ("quality", "expected_y00", "expected_y45", "expected_c00"),
    [
        (1, 255, 255, 255),
        (20, 40, 255, 43),
        (50, 16, 109, 17),
        (75, 8, 55, 9),
        (90, 3, 22, 3),
        (100, 1, 1, 1),
    ],
)
def test_quality_scaling_matches_selected_values(quality, expected_y00, expected_y45, expected_c00):
    y_table = scaled_quantization_table("Y", quality)
    c_table = scaled_quantization_table("C", quality)

    assert y_table.dtype == np.int16
    assert y_table[0, 0] == expected_y00
    assert y_table[4, 5] == expected_y45
    assert c_table[0, 0] == expected_c00
    assert np.all((1 <= y_table) & (y_table <= 255))
    assert np.all((1 <= c_table) & (c_table <= 255))


def test_default_quality_is_75_and_base_tables_are_not_mutated():
    y_before = LUMINANCE_QUANTIZATION_TABLE.copy()
    c_before = CHROMINANCE_QUANTIZATION_TABLE.copy()

    default = scaled_quantization_table("Y")
    at_75 = scaled_quantization_table("Y", DEFAULT_QUALITY)
    scaled_quantization_table("C", 20)
    scaled_quantization_table("Y", 90)

    np.testing.assert_array_equal(default, at_75)
    np.testing.assert_array_equal(LUMINANCE_QUANTIZATION_TABLE, y_before)
    np.testing.assert_array_equal(CHROMINANCE_QUANTIZATION_TABLE, c_before)


@pytest.mark.parametrize("quality", [0, -1, 101, 1.0, "75", True, None])
def test_invalid_quality_is_rejected(quality):
    with pytest.raises((TypeError, ValueError)):
        scaled_quantization_table("Y", quality)


@pytest.mark.parametrize("component", ["y", "Cb", "Cr", "", 1, None])
def test_invalid_component_is_rejected(component):
    with pytest.raises((TypeError, ValueError)):
        scaled_quantization_table(component, 75)


def test_quantize_known_positive_negative_and_tie_values():
    table = np.full((8, 8), 2, dtype=np.int16)
    coefficients = np.zeros((8, 8), dtype=np.float64)
    coefficients[0, :6] = [5.0, -5.0, 3.0, -3.0, 1.0, -1.0]

    result = quantize(coefficients, table)

    assert result.dtype == np.int16
    assert result.shape == coefficients.shape
    np.testing.assert_array_equal(result[0, :6], [2, -2, 2, -2, 0, 0])
    assert np.count_nonzero(result[1:]) == 0


def test_quantize_preserves_multiple_block_layouts():
    table = np.ones((8, 8), dtype=np.int16)
    coefficients = np.linspace(0, 32767, num=30 * 40 * 64, dtype=np.float64).reshape(
        30, 40, 8, 8
    )

    result = quantize(coefficients, table)

    assert result.shape == (30, 40, 8, 8)
    assert result.dtype == np.int16
    assert result[0, 0, 0, 0] == 0
    assert result[-1, -1, -1, -1] == 32767


def test_quantize_supports_chroma_block_layout():
    coefficients = np.full((15, 20, 8, 8), 12.0, dtype=np.float64)
    result = quantize(coefficients, np.full((8, 8), 3, dtype=np.int16))
    assert result.shape == coefficients.shape
    assert np.all(result == 4)


def test_quantize_rejects_int16_overflow_and_non_finite_values():
    table = np.ones((8, 8), dtype=np.int16)
    overflow = np.full((8, 8), 32767.6, dtype=np.float64)
    with pytest.raises(OverflowError):
        quantize(overflow, table)

    for value in (np.nan, np.inf, -np.inf):
        invalid = np.zeros((8, 8), dtype=np.float64)
        invalid[0, 0] = value
        with pytest.raises(ValueError):
            quantize(invalid, table)


@pytest.mark.parametrize(
    "coefficients, table",
    [
        (np.zeros((8, 7), dtype=np.float64), np.ones((8, 8), dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.int16), np.ones((8, 8), dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.float64), np.ones((7, 8), dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.float64), np.zeros((8, 8), dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.float64), np.full((8, 8), 256, dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.float64), np.ones((8, 8), dtype=np.float64)),
    ],
)
def test_quantize_rejects_invalid_contracts(coefficients, table):
    with pytest.raises((TypeError, ValueError)):
        quantize(coefficients, table)


def test_dequantize_returns_float64_and_avoids_integer_overflow():
    coefficients = np.full((2, 8, 8), 32767, dtype=np.int16)
    table = np.full((8, 8), 255, dtype=np.int16)

    result = dequantize(coefficients, table)

    assert result.shape == coefficients.shape
    assert result.dtype == np.float64
    assert result[0, 0, 0] == pytest.approx(32767.0 * 255.0)


def test_dequantize_known_values():
    coefficients = np.zeros((8, 8), dtype=np.int16)
    coefficients[0, :4] = [3, -2, 0, 10]
    table = np.full((8, 8), 4, dtype=np.int16)

    result = dequantize(coefficients, table)

    np.testing.assert_array_equal(result[0, :4], [12.0, -8.0, 0.0, 40.0])


@pytest.mark.parametrize(
    "coefficients, table",
    [
        (np.zeros((8, 8), dtype=np.float64), np.ones((8, 8), dtype=np.int16)),
        (np.zeros((8, 7), dtype=np.int16), np.ones((8, 8), dtype=np.int16)),
        (np.zeros((8, 8), dtype=np.int16), np.ones((8, 8), dtype=np.float64)),
    ],
)
def test_dequantize_rejects_invalid_contracts(coefficients, table):
    with pytest.raises((TypeError, ValueError)):
        dequantize(coefficients, table)


def test_dct_quantization_dequantization_idct_pipeline_is_compatible():
    block = np.arange(64, dtype=np.float64).reshape(8, 8)
    coefficients = dct2(block - 128.0)
    table = np.ones((8, 8), dtype=np.int16)

    reconstructed = idct2(dequantize(quantize(coefficients, table), table)) + 128.0

    assert reconstructed.shape == block.shape
    assert reconstructed.dtype == np.float64
    assert np.all(np.isfinite(reconstructed))
    assert np.max(np.abs(reconstructed - block)) < 0.25
