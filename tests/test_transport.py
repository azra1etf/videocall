import os
import pytest

from transport import (
    DEFAULT_MAX_PAYLOAD,
    FrameReassembler,
    PacketError,
    UdpVideoReceiver,
    UdpVideoSender,
    fragment_frame,
    unpack_packet,
)


def test_fragment_and_reassemble_out_of_order_and_duplicates():
    payload = os.urandom(DEFAULT_MAX_PAYLOAD * 3 + 250)
    packets = fragment_frame(payload, frame_id=10, timestamp=1200, quality=80)
    assert len(packets) == 4

    reassembler = FrameReassembler()

    assert reassembler.add_packet(*unpack_packet(packets[0]), now=1.0) is None
    assert reassembler.add_packet(*unpack_packet(packets[0]), now=1.0) is None
    assert reassembler.add_packet(*unpack_packet(packets[3]), now=1.0) is None
    assert reassembler.add_packet(*unpack_packet(packets[1]), now=1.0) is None
    assert reassembler.add_packet(*unpack_packet(packets[2]), now=1.0) is None
    frame = reassembler.add_packet(*unpack_packet(packets[0]), now=1.0)

    assert frame is not None
    assert frame.frame_id == 10
    assert frame.quality == 80
    assert frame.data == payload


def test_missing_fragment_dropped_when_newer_frame_completes():
    f1 = fragment_frame(os.urandom(3000), frame_id=1, timestamp=100, quality=70)
    f2 = fragment_frame(os.urandom(500), frame_id=2, timestamp=133, quality=70)

    reassembler = FrameReassembler()
    reassembler.add_packet(*unpack_packet(f1[0]), now=1.0)
    completed = reassembler.add_packet(*unpack_packet(f2[0]), now=1.05)

    assert completed is not None
    assert completed.frame_id == 2
    assert 1 not in reassembler._pending


def test_unpack_rejects_corrupt_packet():
    with pytest.raises(PacketError):
        unpack_packet(b"BAD")


def test_udp_sender_receiver_loopback():
    receiver = UdpVideoReceiver("127.0.0.1", 0, timeout=1.0)
    sender = UdpVideoSender("127.0.0.1", receiver.bind_port)
    raw = os.urandom(3500)
    try:
        sent = sender.send_frame(raw, frame_id=7, timestamp=500, quality=85)
        assert sent == 3
        received = receiver.recv_frame()
        assert received is not None
        assert received.frame_id == 7
        assert received.data == raw
    finally:
        sender.close()
        receiver.close()