
from transport.fragmenter import fragment_frame
from transport.packet import unpack_packet
from transport.reassembler import FrameReassembler


def test_fragmentation_and_reassembly():
    original = bytes(range(256)) * 50

    packets = fragment_frame(
        original,
        frame_id=10,
        timestamp=12345,
        quality=85,
    )

    receiver = FrameReassembler()
    result = None

    for packet in packets:
        header, payload = unpack_packet(packet)
        result = receiver.add_packet(header, payload)

    assert result is not None
    assert result.data == original
    assert result.frame_id == 10
    assert result.timestamp == 12345
    assert result.quality == 85


def test_out_of_order_packet_delivery():
    original = b"VIDEO_FRAME_DATA_" * 200

    packets = fragment_frame(
        original,
        frame_id=20,
        timestamp=200,
        quality=90,
    )

    receiver = FrameReassembler()
    result = None

    for packet in reversed(packets):
        header, payload = unpack_packet(packet)
        result = receiver.add_packet(header, payload)

    assert result is not None
    assert result.data == original


def test_multiple_frames():
    receiver = FrameReassembler()

    frames = {
        1: b"FIRST_VIDEO_FRAME_" * 100,
        2: b"SECOND_VIDEO_FRAME_" * 100,
    }

    results = {}

    for frame_id, original in frames.items():
        packets = fragment_frame(
            original,
            frame_id=frame_id,
            timestamp=1000 + frame_id,
            quality=80,
        )

        for packet in packets:
            header, payload = unpack_packet(packet)
            result = receiver.add_packet(header, payload)

            if result is not None:
                results[frame_id] = result.data

    assert results == frames
