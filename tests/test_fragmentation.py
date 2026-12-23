import pytest

from transport.fragmentation import (
    split_frame,
    MAX_PAYLOAD_SIZE,
)


@pytest.mark.parametrize("size, expected_count", [
    (1, 1),
    (500, 1),
    (1400, 1),
    (1401, 2),
    (2800, 2),
    (3500, 3),
    (10000, 8),
    (100000, 72),
])
def test_fragment_count(size, expected_count):
    frame = bytes(size)
    fragments = split_frame(frame)

    assert len(fragments) == expected_count


def test_fragment_size():
    frame = bytes(5000)
    fragments = split_frame(frame)

    for fragment in fragments:
        assert 0 < len(fragment) <= MAX_PAYLOAD_SIZE


def test_last_fragment_size():
    frame = bytes(3500)
    fragments = split_frame(frame)

    assert len(fragments[0]) == 1400
    assert len(fragments[1]) == 1400
    assert len(fragments[2]) == 700


def test_frame_reconstruction():
    frame = bytes(range(256)) * 20

    fragments = split_frame(frame)
    reconstructed = b"".join(fragments)

    assert reconstructed == frame


def test_empty_frame():
    with pytest.raises(ValueError):
        split_frame(b"")


def test_invalid_input():
    with pytest.raises(TypeError):
        split_frame("invalid frame")