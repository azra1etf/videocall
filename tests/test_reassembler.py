
import pytest

from transport.packet import VideoPacketHeader
from transport.reassembler import FrameReassembler


def make_header(frame_id, fragment_id, total, timestamp=100, quality=80):
    return VideoPacketHeader(
        frame_id=frame_id,
        fragment_id=fragment_id,
        total_fragments=total,
        timestamp=timestamp,
        quality=quality,
        payload_len=3,
    )


def test_single_fragment():
    receiver = FrameReassembler()

    result = receiver.add_packet(
        make_header(1, 0, 1), b"ABC"
    )

    assert result.data == b"ABC"
    assert result.frame_id == 1


def test_ordered_fragments():
    receiver = FrameReassembler()

    assert receiver.add_packet(make_header(1, 0, 3), b"ABC") is None
    assert receiver.add_packet(make_header(1, 1, 3), b"DEF") is None

    result = receiver.add_packet(make_header(1, 2, 3), b"GHI")

    assert result.data == b"ABCDEFGHI"


def test_out_of_order_fragments():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 2, 3), b"GHI")
    receiver.add_packet(make_header(1, 0, 3), b"ABC")

    result = receiver.add_packet(make_header(1, 1, 3), b"DEF")

    assert result.data == b"ABCDEFGHI"


def test_duplicate_fragment():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 2), b"ABC")
    receiver.add_packet(make_header(1, 0, 2), b"XYZ")

    result = receiver.add_packet(make_header(1, 1, 2), b"DEF")

    assert result.data == b"XYZDEF"


def test_missing_fragment():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 3), b"ABC")
    result = receiver.add_packet(make_header(1, 2, 3), b"GHI")

    assert result is None


def test_multiple_frames():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 2), b"ABC")
    receiver.add_packet(make_header(2, 0, 2), b"123")

    result1 = receiver.add_packet(make_header(1, 1, 2), b"DEF")
    result2 = receiver.add_packet(make_header(2, 1, 2), b"456")

    assert result1.data == b"ABCDEF"
    assert result2.data == b"123456"


def test_memory_cleanup():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 2), b"ABC")
    receiver.add_packet(make_header(1, 1, 2), b"DEF")

    assert 1 not in receiver._pending


def test_last_completed_frame():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 1), b"ABC")

    assert receiver.last_frame.data == b"ABC"

    receiver.add_packet(make_header(1, 0, 1), b"XYZ")

    assert receiver.last_frame.data == b"ABC"


def test_ttl_expiration():
    receiver = FrameReassembler(ttl_seconds=0.5)

    receiver.add_packet(
        make_header(1, 0, 2), b"ABC", now=1.0
    )

    result = receiver.add_packet(
        make_header(1, 1, 2), b"DEF", now=1.6
    )

    assert result is None
    assert 1 in receiver._pending

    # Stari fragment je odbacen, ostao je samo novi.
    assert receiver._pending[1].created_at == 1.6
    assert receiver._pending[1].chunks == {1: b"DEF"}


def test_max_pending_frames():
    receiver = FrameReassembler(max_pending_frames=2)

    receiver.add_packet(make_header(1, 0, 2), b"ABC", now=1.0)
    receiver.add_packet(make_header(2, 0, 2), b"DEF", now=1.0)
    receiver.add_packet(make_header(3, 0, 2), b"GHI", now=1.0)

    assert len(receiver._pending) == 2


def test_inconsistent_fragment_count():
    receiver = FrameReassembler()

    receiver.add_packet(make_header(1, 0, 3), b"ABC")

    result = receiver.add_packet(make_header(1, 1, 4), b"DEF")

    assert result is None


def test_timestamp_and_quality():
    receiver = FrameReassembler()

    result = receiver.add_packet(
        make_header(1, 0, 1, timestamp=12345, quality=90),
        b"ABC",
    )

    assert result.timestamp == 12345
    assert result.quality == 90
