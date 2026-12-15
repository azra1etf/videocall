import zlib
import numpy as np
import pytest

from codec.frame_format import (
    EXPECTED_HEIGHT,
    EXPECTED_RAW_BYTES,
    EXPECTED_WIDTH,
    HEADER_SIZE,
    HEADER_STRUCT,
    MAGIC,
    VERSION,
    FrameFormatError,
    FrameMetadata,
    pack_frame,
    unpack_frame,
)


def _make_deterministic_coeffs():
    rng = np.random.default_rng(42)
    y = rng.integers(-2048, 2048, size=(1200, 64), dtype=np.int16)
    cb = rng.integers(-1024, 1024, size=(300, 64), dtype=np.int16)
    cr = rng.integers(-1024, 1024, size=(300, 64), dtype=np.int16)

    y[0, 0] = 0
    y[0, 1] = 32767
    y[0, 2] = -32768
    cb[10, :] = 0
    cr[-1, -1] = -1
    return y, cb, cr


def test_pack_unpack_roundtrip():
    y, cb, cr = _make_deterministic_coeffs()
    quality = 75

    packed = pack_frame(y, cb, cr, quality=quality)
    assert isinstance(packed, bytes)
    assert packed[:4] == MAGIC
    assert len(packed) > HEADER_SIZE

    y_out, cb_out, cr_out, meta = unpack_frame(packed)

    assert isinstance(meta, FrameMetadata)
    assert meta.width == EXPECTED_WIDTH
    assert meta.height == EXPECTED_HEIGHT
    assert meta.quality == quality
    assert meta.version == VERSION

    assert y_out.dtype == np.int16 and y_out.shape == (1200, 64)
    assert cb_out.dtype == np.int16 and cb_out.shape == (300, 64)
    assert cr_out.dtype == np.int16 and cr_out.shape == (300, 64)

    np.testing.assert_array_equal(y_out, y)
    np.testing.assert_array_equal(cb_out, cb)
    np.testing.assert_array_equal(cr_out, cr)


def test_pack_all_zeros_compresses_heavily():
    y = np.zeros((1200, 64), dtype=np.int16)
    cb = np.zeros((300, 64), dtype=np.int16)
    cr = np.zeros((300, 64), dtype=np.int16)

    packed = pack_frame(y, cb, cr, quality=50)
    assert len(packed) < 1000

    y_out, cb_out, cr_out, meta = unpack_frame(packed)
    assert meta.quality == 50
    np.testing.assert_array_equal(y_out, y)
    np.testing.assert_array_equal(cb_out, cb)
    np.testing.assert_array_equal(cr_out, cr)


@pytest.mark.parametrize("bad_quality_type", [75.5, "75", True, False, None])
def test_pack_invalid_quality_type(bad_quality_type):
    y, cb, cr = _make_deterministic_coeffs()
    with pytest.raises(TypeError):
        pack_frame(y, cb, cr, quality=bad_quality_type)


@pytest.mark.parametrize("bad_quality_value", [0, -5, 101, 255])
def test_pack_invalid_quality_value(bad_quality_value):
    y, cb, cr = _make_deterministic_coeffs()
    with pytest.raises(ValueError):
        pack_frame(y, cb, cr, quality=bad_quality_value)


def test_pack_invalid_shapes_and_dtypes():
    y, cb, cr = _make_deterministic_coeffs()

    with pytest.raises(TypeError):
        pack_frame(y.tolist(), cb, cr, quality=75)

    with pytest.raises(ValueError):
        pack_frame(y[:-1], cb, cr, quality=75)

    with pytest.raises(ValueError):
        pack_frame(y, cb.reshape(600, 32), cr, quality=75)

    with pytest.raises(ValueError):
        pack_frame(y.astype(np.int32), cb, cr, quality=75)

    with pytest.raises(ValueError):
        pack_frame(y.astype(np.float32), cb, cr, quality=75)


def test_unpack_invalid_input_type():
    with pytest.raises(TypeError):
        unpack_frame("VDCF\x01\x01\x40\x00\xf0\x4b\x78\x9c")


def test_unpack_corrupted_header_fields():
    y, cb, cr = _make_deterministic_coeffs()
    valid = pack_frame(y, cb, cr, quality=80)
    payload = valid[HEADER_SIZE:]

    # Prekratak ulaz (< 11 B)
    with pytest.raises(FrameFormatError):
        unpack_frame(b"VDCF\x01\x01\x40\x00\xf0\x4b")

    # Pogresan magic
    bad_magic = HEADER_STRUCT.pack(b"JPEG", VERSION, EXPECTED_WIDTH, EXPECTED_HEIGHT, 80) + payload
    with pytest.raises(FrameFormatError):
        unpack_frame(bad_magic)

    # Pogresna verzija
    bad_ver = HEADER_STRUCT.pack(MAGIC, 99, EXPECTED_WIDTH, EXPECTED_HEIGHT, 80) + payload
    with pytest.raises(FrameFormatError):
        unpack_frame(bad_ver)

    # Pogresne dimenzije
    bad_dim = HEADER_STRUCT.pack(MAGIC, VERSION, 640, 480, 80) + payload
    with pytest.raises(FrameFormatError):
        unpack_frame(bad_dim)

    # Neispravan quality u zaglavlju
    bad_q = HEADER_STRUCT.pack(MAGIC, VERSION, EXPECTED_WIDTH, EXPECTED_HEIGHT, 0) + payload
    with pytest.raises(FrameFormatError):
        unpack_frame(bad_q)


def test_unpack_corrupted_or_oversized_zlib():
    header = HEADER_STRUCT.pack(MAGIC, VERSION, EXPECTED_WIDTH, EXPECTED_HEIGHT, 75)

    with pytest.raises(FrameFormatError):
        unpack_frame(header + b"not-valid-zlib-stream")

    too_small = header + zlib.compress(b"\x00" * 100)
    with pytest.raises(FrameFormatError):
        unpack_frame(too_small)

    too_large = header + zlib.compress(b"\x00" * (EXPECTED_RAW_BYTES + 2))
    with pytest.raises(FrameFormatError):
        unpack_frame(too_large)
