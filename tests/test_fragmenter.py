
import pytest

from transport.fragmenter import fragment_frame
from transport.packet import unpack_packet, HEADER_SIZE


def test_fragment_count():
    packets = fragment_frame(
        b"A" * 3500,
        frame_id=1,
        timestamp=100,
        quality=80,
    )

    assert len(packets) == 3


def test_single_fragment():
    packets = fragment_frame(
        b"video",
        frame_id=1,
        timestamp=100,
        quality=80,
    )

    assert len(packets) == 1

    header, payload = unpack_packet(packets[0])

    assert payload == b"video"
    assert header.fragment_id == 0
    assert header.total_fragments == 1


def test_maximum_payload_size():
    packets = fragment_frame(
        b"A" * 5000,
        frame_id=10,
        timestamp=200,
        quality=90,
    )

    for packet in packets:
        header, payload = unpack_packet(packet)
        assert len(payload) <= 1400
        assert len(packet) <= HEADER_SIZE + 1400


def test_frame_id_is_same():
    packets = fragment_frame(
        b"A" * 3000,
        frame_id=123,
        timestamp=100,
        quality=75,
    )

    for packet in packets:
        header, _ = unpack_packet(packet)
        assert header.frame_id == 123


def test_fragment_ids():
    packets = fragment_frame(
        b"A" * 3000,
        frame_id=1,
        timestamp=100,
        quality=80,
    )

    headers = [unpack_packet(p)[0] for p in packets]

    assert [h.fragment_id for h in headers] == [0, 1, 2]
    assert all(h.total_fragments == 3 for h in headers)


def test_timestamp_and_quality():
    packets = fragment_frame(
        b"A" * 3000,
        frame_id=1,
        timestamp=12345,
        quality=85,
    )

    for packet in packets:
        header, _ = unpack_packet(packet)
        assert header.timestamp == 12345
        assert header.quality == 85


def test_reconstruction():
    original = bytes(range(256)) * 20

    packets = fragment_frame(
        original,
        frame_id=5,
        timestamp=100,
        quality=80,
    )

    payloads = [unpack_packet(p)[1] for p in packets]

    assert b"".join(payloads) == original


def test_custom_payload_size():
    packets = fragment_frame(
        b"A" * 100,
        frame_id=1,
        timestamp=100,
        quality=80,
        max_payload=30,
    )

    assert len(packets) == 4

    for packet in packets:
        _, payload = unpack_packet(packet)
        assert len(payload) <= 30


def test_empty_frame():
    with pytest.raises(ValueError):
        fragment_frame(
            b"",
            frame_id=1,
            timestamp=100,
            quality=80,
        )


def test_invalid_input_type():
    with pytest.raises(TypeError):
        fragment_frame(
            "video",
            frame_id=1,
            timestamp=100,
            quality=80,
        )


def test_invalid_max_payload():
    with pytest.raises(ValueError):
        fragment_frame(
            b"video",
            frame_id=1,
            timestamp=100,
            quality=80,
            max_payload=1500,
        )


def test_invalid_quality():
    with pytest.raises(ValueError):
        fragment_frame(
            b"video",
            frame_id=1,
            timestamp=100,
            quality=101,
        )
