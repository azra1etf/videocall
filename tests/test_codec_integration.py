import numpy as np
import pytest

from codec.frame_format import FrameFormatError, VERSION, unpack_frame
from codec.jpeg_like import decode_frame, encode_frame
from codec.metrics import psnr

HEIGHT = 240
WIDTH = 320


def _gradient() -> np.ndarray:
    y, x = np.mgrid[:HEIGHT, :WIDTH]
    return np.stack(((x * 255) // (WIDTH - 1), (y * 255) // (HEIGHT - 1), (x + y) % 256), axis=-1).astype(np.uint8)


def _high_frequency() -> np.ndarray:
    y, x = np.mgrid[:HEIGHT, :WIDTH]
    return np.stack(((x * 37 + y * 13) % 256, (x * 11 + y * 29) % 256, (x * 23 + y * 17) % 256), axis=-1).astype(np.uint8)


def test_encode_decode_roundtrip_returns_valid_rgb_frame():
    original = _gradient()

    encoded = encode_frame(original, quality=75)
    reconstructed = decode_frame(encoded)

    assert isinstance(encoded, bytes)
    assert encoded
    assert reconstructed.shape == original.shape
    assert reconstructed.dtype == np.uint8
    assert psnr(original, reconstructed) > 20.0


@pytest.mark.parametrize("quality", [1, 20, 50, 75, 90, 100])
def test_supported_quality_values_produce_decodable_frames(quality):
    original = _gradient()

    encoded = encode_frame(original, quality=quality)
    reconstructed = decode_frame(encoded)
    _, _, _, metadata = unpack_frame(encoded)

    assert isinstance(encoded, bytes)
    assert metadata.version == VERSION
    assert (metadata.width, metadata.height, metadata.quality) == (WIDTH, HEIGHT, quality)
    assert reconstructed.shape == original.shape
    assert reconstructed.dtype == np.uint8


def test_frames_are_independent_of_encoding_and_decoding_order():
    first = np.full((HEIGHT, WIDTH, 3), [30, 100, 220], dtype=np.uint8)
    second = _high_frequency()
    first_encoded = encode_frame(first, quality=20)
    second_encoded = encode_frame(second, quality=90)

    second_decoded = decode_frame(second_encoded)
    first_decoded = decode_frame(first_encoded)
    first_decoded_again = decode_frame(first_encoded)

    assert psnr(first, first_decoded) > 35.0
    assert psnr(second, second_decoded) > 10.0
    np.testing.assert_array_equal(first_decoded_again, first_decoded)


@pytest.mark.parametrize(
    "image",
    [
        np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8),
        np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8),
        np.full((HEIGHT, WIDTH, 3), [10, 180, 70], dtype=np.uint8),
        _gradient(),
        _high_frequency(),
    ],
)
def test_varied_image_content_roundtrips_to_valid_rgb(image):
    reconstructed = decode_frame(encode_frame(image, quality=75))

    assert reconstructed.shape == image.shape
    assert reconstructed.dtype == np.uint8
    assert psnr(image, reconstructed) > 10.0


@pytest.mark.parametrize(
    "rgb, quality, error",
    [
        (None, 75, TypeError),
        (np.zeros((239, WIDTH, 3), dtype=np.uint8), 75, ValueError),
        (np.zeros((HEIGHT, WIDTH, 1), dtype=np.uint8), 75, ValueError),
        (np.zeros((HEIGHT, WIDTH, 3), dtype=np.float32), 75, ValueError),
        (np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8), 0, ValueError),
        (np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8), 101, ValueError),
        (np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8), True, TypeError),
        (np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8), "75", TypeError),
    ],
)
def test_encode_rejects_invalid_public_inputs(rgb, quality, error):
    with pytest.raises(error):
        encode_frame(rgb, quality=quality)


@pytest.mark.parametrize(
    "data, error",
    [
        (None, TypeError),
        ("VDCF", TypeError),
        (b"", FrameFormatError),
        (b"VDCF", FrameFormatError),
    ],
)
def test_decode_rejects_invalid_public_inputs(data, error):
    with pytest.raises(error):
        decode_frame(data)


def test_decode_rejects_corrupted_and_truncated_frames():
    encoded = encode_frame(_gradient(), quality=75)
    corrupted = bytearray(encoded)
    corrupted[0:4] = b"FAIL"

    with pytest.raises(FrameFormatError):
        decode_frame(corrupted)
    with pytest.raises(FrameFormatError):
        decode_frame(encoded[:-1])
