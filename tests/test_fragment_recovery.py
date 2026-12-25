"""Automatizovani testovi izgubljenih, dupliranih i vanrednih fragmenata (PB-24)."""

import pytest

from transport.fragmenter import fragment_frame
from transport.packet import VideoPacketHeader
from transport.reassembler import FrameReassembler, SafeFrameDecoder


def test_out_of_order_and_interleaved_udp_packets():
    reassembler = FrameReassembler(max_pending_frames=8, ttl_seconds=0.5)

    frame1_data = b"FREJM_JEDAN_" * 300  # više UDP fragmenata
    frame2_data = b"FREJM_DVA___" * 300
    packets1 = fragment_frame(frame1_data, frame_id=1, timestamp=100, quality=80)
    packets2 = fragment_frame(frame2_data, frame_id=2, timestamp=166, quality=80)
    assert len(packets1) >= 3 and len(packets2) >= 3

    # Isporučujemo naizmjenično i obrnutim redoslijedom
    assert reassembler.add_datagram(packets1[-1], now=1.0) is None
    assert reassembler.add_datagram(packets2[-1], now=1.01) is None
    assert reassembler.add_datagram(packets1[0], now=1.02) is None
    assert reassembler.add_datagram(packets2[0], now=1.03) is None

    res1 = None
    for pkt in packets1[1:-1]:
        res1 = reassembler.add_datagram(pkt, now=1.04)
    assert res1 is not None
    assert res1.data == frame1_data

    res2 = None
    for pkt in packets2[1:-1]:
        res2 = reassembler.add_datagram(pkt, now=1.05)
    assert res2 is not None
    assert res2.data == frame2_data
    assert reassembler.pending_frame_count == 0
    assert reassembler.pending_bytes == 0


def test_duplicate_fragments_do_not_duplicate_bytes_or_break_frame():
    reassembler = FrameReassembler(ttl_seconds=0.5)
    original = b"DUPLICATE_TEST_" * 250
    packets = fragment_frame(original, frame_id=5, timestamp=500, quality=75)
    assert len(packets) >= 3

    # Višestruko slanje istih fragmenata ne smije kompletirati frejm prerano
    assert reassembler.add_datagram(packets[0], now=1.0) is None
    assert reassembler.add_datagram(packets[0], now=1.01) is None
    assert reassembler.add_datagram(packets[1], now=1.02) is None
    assert reassembler.add_datagram(packets[0], now=1.03) is None
    assert reassembler.add_datagram(packets[1], now=1.04) is None
    assert reassembler.duplicate_fragments == 3

    result = None
    for pkt in packets[2:]:
        result = reassembler.add_datagram(pkt, now=1.05)

    assert result is not None
    assert result.data == original
    assert len(result.data) == len(original)

    # Duplikat već završenog frejma se ignoriše i ne mijenja last_frame
    assert reassembler.add_datagram(packets[-1], now=1.06) is None
    assert reassembler.duplicate_fragments == 4
    assert reassembler.last_frame == result


def test_incomplete_frame_expires_on_timeout_and_frees_memory():
    reassembler = FrameReassembler(ttl_seconds=0.2)
    original = b"A" * 3500
    packets = fragment_frame(original, frame_id=10, timestamp=1000, quality=70)
    assert len(packets) == 3

    # Stižu samo 2 od 3 fragmenta (jedan je izgubljen)
    assert reassembler.add_datagram(packets[0], now=10.0) is None
    assert reassembler.add_datagram(packets[2], now=10.05) is None
    assert reassembler.pending_frame_count == 1
    assert reassembler.pending_bytes > 0

    # Prije isteka TTL-a frejm još čeka
    assert reassembler.cleanup_expired(now=10.19) == []
    assert reassembler.pending_frame_count == 1

    # Nakon isteka TTL-a nepotpun frejm se odbacuje i memorija se oslobađa
    dropped = reassembler.cleanup_expired(now=10.21)
    assert dropped == [10]
    assert reassembler.dropped_frames == 1
    assert reassembler.pending_frame_count == 0
    assert reassembler.pending_bytes == 0


def test_continuous_packet_loss_frees_memory_via_ttl_and_max_pending():
    reassembler = FrameReassembler(max_pending_frames=4, ttl_seconds=0.2)

    now = 0.0
    for frame_id in range(1, 100):
        packets = fragment_frame(b"Z" * 2000, frame_id=frame_id, timestamp=frame_id * 66, quality=60)
        # Drugi fragment se stalno gubi
        assert reassembler.add_datagram(packets[0], now=now) is None
        now += 0.05

    assert reassembler.pending_frame_count <= 4
    assert reassembler.pending_bytes <= 4 * 1400

    reassembler.cleanup_expired(now=now + 0.5)
    assert reassembler.pending_frame_count == 0
    assert reassembler.pending_bytes == 0


def test_incomplete_corrupted_or_dropped_frames_never_reach_decoder_and_keep_last_valid():
    decoded_payloads: list[bytes] = []

    def fake_decoder(data: bytes) -> str:
        decoded_payloads.append(data)
        if data == b"BAD_PAYLOAD":
            raise ValueError("neispravan sadržaj frejma")
        return f"SLIKA:{data.decode()}"

    reassembler = FrameReassembler(ttl_seconds=0.2)
    guard = SafeFrameDecoder(reassembler=reassembler, decoder=fake_decoder)

    # 1. Prvi ispravan frejm (fragmenti van redoslijeda + duplikat)
    pkts_1 = fragment_frame(b"OK_1_" * 400, frame_id=1, timestamp=10, quality=80)
    assert guard.process_datagram(pkts_1[1], now=1.0) is None
    assert decoded_payloads == []  # nepotpun frejm nije poslan dekoderu
    assert guard.last_decoded_frame is None

    assert guard.process_datagram(pkts_1[1], now=1.01) is None
    decoded_1 = guard.process_datagram(pkts_1[0], now=1.02)
    assert decoded_1 == f"SLIKA:{(b'OK_1_' * 400).decode()}"
    assert len(decoded_payloads) == 1
    assert guard.frame_for_display() == decoded_1

    # 2. Drugi frejm gubi fragment i ističe mu TTL -> dekoder nije pozvan, ostaje decoded_1
    pkts_2 = fragment_frame(b"LOST_" * 400, frame_id=2, timestamp=76, quality=80)
    assert guard.process_datagram(pkts_2[0], now=1.10) is None
    assert reassembler.cleanup_expired(now=1.35) == [2]
    assert len(decoded_payloads) == 1
    assert guard.frame_for_display() == decoded_1

    # 3. Oštećen UDP datagram -> ne ruši program, dekoder nije pozvan, ostaje decoded_1
    assert guard.frame_for_display(b"los_paket", now=1.36) == decoded_1
    assert reassembler.invalid_packets == 1
    assert len(decoded_payloads) == 1

    # 4. Kompletan ali oštećen payload -> greška u dekoderu obrađena, ostaje decoded_1
    pkts_3 = fragment_frame(b"BAD_PAYLOAD", frame_id=3, timestamp=140, quality=80)
    assert guard.frame_for_display(pkts_3[0], now=1.40) == decoded_1
    assert guard.decode_errors == 1

    # 5. Sljedeći ispravan frejm normalno ažurira prikaz
    pkts_4 = fragment_frame(b"OK_4", frame_id=4, timestamp=200, quality=80)
    assert guard.frame_for_display(pkts_4[0], now=1.45) == "SLIKA:OK_4"


def test_out_of_range_fragment_index_is_rejected_without_crashing():
    reassembler = FrameReassembler()
    bad_header = VideoPacketHeader(
        frame_id=1,
        fragment_id=3,
        total_fragments=3,
        timestamp=100,
        quality=80,
        payload_len=3,
    )
    assert reassembler.add_packet(bad_header, b"ABC") is None
    assert reassembler.invalid_packets == 1
    assert reassembler.pending_frame_count == 0


@pytest.mark.parametrize("bad_pending", [0, -1, True])
def test_invalid_max_pending_frames_raises(bad_pending):
    with pytest.raises(ValueError):
        FrameReassembler(max_pending_frames=bad_pending)


@pytest.mark.parametrize("bad_ttl", [0, -0.5, float("inf"), float("nan"), False])
def test_invalid_ttl_raises(bad_ttl):
    with pytest.raises(ValueError):
        FrameReassembler(ttl_seconds=bad_ttl)