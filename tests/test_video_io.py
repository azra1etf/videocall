"""Automatizovani testovi čitanja video fajla i prikaza frejmova (PB-25)."""

import threading

import cv2
import numpy as np
import pytest

from client.video_io import (
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    FrameRatePacer,
    VideoDisplay,
    VideoFileReader,
    play_video_file,
)


class FakeCV2:
    """Lagani zamjenski OpenCV modul za testiranje prikaza bez GUI prozora."""

    COLOR_RGB2BGR = cv2.COLOR_RGB2BGR

    def __init__(self, keys=None):
        self.shown: list[tuple[str, np.ndarray]] = []
        self.destroyed: list[str] = []
        self._keys = list(keys or [])

    def cvtColor(self, image, code):
        return cv2.cvtColor(image, code)

    def imshow(self, window_name, bgr_frame):
        self.shown.append((window_name, bgr_frame.copy()))

    def waitKey(self, delay):
        if self._keys:
            return self._keys.pop(0)
        return -1

    def destroyWindow(self, window_name):
        self.destroyed.append(window_name)

    def __getattr__(self, name):
        return getattr(cv2, name)


def _create_sample_video(path, frames_rgb, fps=15.0):
    height, width = frames_rgb[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened()
    try:
        for frame in frames_rgb:
            writer.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    finally:
        writer.release()


def _solid_rgb(width, height, color):
    return np.full((height, width, 3), color, dtype=np.uint8)


def test_reader_reads_frames_in_order_and_resizes_to_320x240_rgb(tmp_path):
    video_path = tmp_path / "sample.avi"
    source_frames = [
        _solid_rgb(640, 480, [255, 0, 0]),   # crveni (R kanal dominantan)
        _solid_rgb(640, 480, [0, 255, 0]),   # zeleni (G kanal dominantan)
        _solid_rgb(640, 480, [0, 0, 255]),   # plavi (B kanal dominantan)
    ]
    _create_sample_video(video_path, source_frames, fps=15.0)

    with VideoFileReader(video_path) as reader:
        assert reader.source_fps == pytest.approx(15.0, abs=1.0)
        read_frames = list(reader)

    assert len(read_frames) == 3
    for idx, frame in enumerate(read_frames):
        assert frame.shape == (DEFAULT_HEIGHT, DEFAULT_WIDTH, 3)
        assert frame.dtype == np.uint8
        # Provjera RGB redoslijeda i poretka frejmova
        center_pixel = frame[120, 160]
        assert int(np.argmax(center_pixel)) == idx
        assert center_pixel[idx] > 200

    assert reader.is_closed
    assert reader.read_frame() is None


def test_reader_raises_for_missing_or_corrupted_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        VideoFileReader(tmp_path / "nepostojeci.avi")

    broken = tmp_path / "broken.avi"
    broken.write_bytes(b"nije video fajl")
    with pytest.raises(OSError):
        VideoFileReader(broken)


def test_display_converts_rgb_to_bgr_and_keeps_last_valid_frame():
    fake_cv = FakeCV2()
    display = VideoDisplay("Test prozor", cv2_module=fake_cv)

    first = _solid_rgb(320, 240, [200, 50, 10])
    assert display.show(first) is True
    assert len(fake_cv.shown) == 1
    assert fake_cv.shown[0][0] == "Test prozor"
    # RGB [200, 50, 10] u OpenCV BGR mora biti [10, 50, 200]
    assert np.array_equal(fake_cv.shown[0][1][0, 0], [10, 50, 200])

    # Novi frejm nije dostupan (None) -> ostaje i prikazuje se posljednji ispravan
    assert display.show(None) is True
    assert len(fake_cv.shown) == 2
    assert np.array_equal(fake_cv.shown[1][1][0, 0], [10, 50, 200])
    assert np.array_equal(display.last_frame, first)

    display.close()
    display.close()  # idempotentno zatvaranje
    assert display.is_closed
    assert fake_cv.destroyed == ["Test prozor"]


def test_display_ignores_none_before_first_frame_and_stops_on_key():
    fake_cv = FakeCV2(keys=[-1, ord("q")])
    display = VideoDisplay(cv2_module=fake_cv)

    assert display.show(None) is True
    assert fake_cv.shown == []

    assert display.show(_solid_rgb(320, 240, [10, 20, 30])) is False
    display.close()


def test_display_rejects_invalid_frame_shape():
    display = VideoDisplay(cv2_module=FakeCV2())
    with pytest.raises(ValueError):
        display.show(np.zeros((240, 320), dtype=np.uint8))


def test_frame_rate_pacer_sleeps_to_maintain_target_fps():
    now = [0.0]
    sleeps: list[float] = []

    def fake_clock():
        return now[0]

    def fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    pacer = FrameRatePacer(fps=10.0, clock=fake_clock, sleep_fn=fake_sleep)
    pacer.wait_next()  # prvi frejm odmah
    now[0] += 0.02     # simulacija 20 ms obrade
    pacer.wait_next()  # treba čekati preostalih 80 ms do 100 ms intervala
    now[0] += 0.03
    pacer.wait_next()

    assert len(sleeps) == 2
    assert sleeps[0] == pytest.approx(0.08)
    assert sleeps[1] == pytest.approx(0.07)


def test_play_video_file_applies_processor_and_keeps_last_frame_on_drop(tmp_path):
    video_path = tmp_path / "playback.avi"
    source_frames = [
        _solid_rgb(320, 240, [255, 0, 0]),
        _solid_rgb(320, 240, [0, 255, 0]),
        _solid_rgb(320, 240, [0, 0, 255]),
    ]
    _create_sample_video(video_path, source_frames, fps=15.0)

    fake_cv = FakeCV2()
    seen_shapes = []
    call_index = [0]
    sleeps = []
    now = [0.0]

    def fake_sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    def processor(rgb_frame):
        seen_shapes.append((rgb_frame.shape, rgb_frame.dtype))
        idx = call_index[0]
        call_index[0] += 1
        # Drugi frejm simulira nedostupan/odbačen frejm (None)
        return None if idx == 1 else rgb_frame

    display = VideoDisplay("Test", cv2_module=fake_cv)
    try:
        count = play_video_file(
            video_path,
            fps=15.0,
            frame_processor=processor,
            display=display,
            clock=lambda: now[0],
            sleep_fn=fake_sleep,
        )
    finally:
        display.close()

    assert count == 3
    assert seen_shapes == [((240, 320, 3), np.uint8)] * 3
    assert len(sleeps) == 2
    assert all(s == pytest.approx(1.0 / 15.0) for s in sleeps)
    # Na indeksu 1 prikazan je posljednji ispravni frejm (indeks 0 - crveni)
    assert fake_cv.shown[1][1][120, 160, 2] > 200  # BGR kanal 2 je R
    # Na indeksu 2 prikazan je plavi frejm
    assert fake_cv.shown[2][1][120, 160, 0] > 200  # BGR kanal 0 je B


def test_play_video_file_stops_cleanly_on_stop_event(tmp_path):
    video_path = tmp_path / "stop.avi"
    frames = [_solid_rgb(320, 240, [100, 150, 200]) for _ in range(5)]
    _create_sample_video(video_path, frames, fps=15.0)

    stop_event = threading.Event()
    fake_cv = FakeCV2()

    def stop_after_two(frame):
        stop_after_two.calls += 1
        if stop_after_two.calls >= 2:
            stop_event.set()
        return frame

    stop_after_two.calls = 0

    count = play_video_file(
        video_path,
        fps=15.0,
        frame_processor=stop_after_two,
        stop_event=stop_event,
        clock=lambda: 0.0,
        sleep_fn=lambda _: None,
        cv2_module=fake_cv,
    )

    assert count == 2
    assert fake_cv.destroyed == ["Video poziv"]