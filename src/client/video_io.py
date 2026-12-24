"""Čitanje video fajla i prikaz rekonstruisanog video toka pomoću OpenCV-a."""

import math
import os
from pathlib import Path
import threading
import time
from typing import Callable

import cv2
import numpy as np

DEFAULT_WIDTH = 320
DEFAULT_HEIGHT = 240
DEFAULT_FPS = 15.0
DEFAULT_WINDOW_NAME = "Video poziv"


def _validate_positive_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} mora biti pozitivan cijeli broj")
    return value


def _validate_fps(fps: float) -> float:
    if isinstance(fps, bool) or not isinstance(fps, (int, float)):
        raise ValueError("fps mora biti pozitivan broj")
    value = float(fps)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("fps mora biti konačan pozitivan broj")
    return value


def _prepare_rgb_frame(
    bgr_frame: np.ndarray,
    width: int,
    height: int,
    cv2_module=cv2,
) -> np.ndarray:
    """Prilagođava BGR frejm zadatoj rezoluciji i pretvara ga u RGB uint8."""
    src_height, src_width = bgr_frame.shape[:2]
    if src_height != height or src_width != width:
        interpolation = (
            cv2_module.INTER_AREA
            if src_height > height or src_width > width
            else cv2_module.INTER_LINEAR
        )
        bgr_frame = cv2_module.resize(
            bgr_frame, (width, height), interpolation=interpolation
        )
    rgb = cv2_module.cvtColor(bgr_frame, cv2_module.COLOR_BGR2RGB)
    return np.ascontiguousarray(rgb, dtype=np.uint8)


class VideoFileReader:
    """Sekvencijalno učitava video fajl i vraća RGB frejmove dimenzija 240 × 320 × 3."""

    def __init__(
        self,
        path: str | os.PathLike[str],
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        *,
        cv2_module=cv2,
    ):
        self.path = Path(path)
        self.width = _validate_positive_int(width, "width")
        self.height = _validate_positive_int(height, "height")
        self._cv2 = cv2_module
        self._closed = False

        if not self.path.is_file():
            raise FileNotFoundError(f"Video fajl ne postoji: {self.path}")

        cap = self._cv2.VideoCapture(str(self.path))
        if not cap.isOpened():
            cap.release()
            raise OSError(f"Nije moguće otvoriti video fajl: {self.path}")
        self._cap = cap

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def source_fps(self) -> float:
        """FPS zapisan u metapodacima fajla ili 0.0 ako nije dostupan."""
        if self._closed:
            return 0.0
        raw_fps = float(self._cap.get(self._cv2.CAP_PROP_FPS))
        if not math.isfinite(raw_fps) or raw_fps <= 0.0:
            return 0.0
        return raw_fps

    def read_frame(self) -> np.ndarray | None:
        """Čita sljedeći frejm u RGB formatu (H, W, 3) ili vraća None na kraju fajla."""
        if self._closed:
            return None
        ok, bgr_frame = self._cap.read()
        if not ok or bgr_frame is None:
            return None
        return _prepare_rgb_frame(
            bgr_frame, self.width, self.height, cv2_module=self._cv2
        )

    def __iter__(self):
        return self

    def __next__(self) -> np.ndarray:
        frame = self.read_frame()
        if frame is None:
            raise StopIteration
        return frame

    def close(self) -> None:
        """Oslobađa VideoCapture resurs (idempotentno)."""
        if self._closed:
            return
        self._closed = True
        self._cap.release()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class VideoDisplay:
    """Prikazuje RGB frejmove u OpenCV prozoru i čuva posljednji ispravan frejm."""

    def __init__(
        self,
        window_name: str = DEFAULT_WINDOW_NAME,
        *,
        stop_keys: tuple[int, ...] = (ord("q"), 27),
        cv2_module=cv2,
    ):
        if not isinstance(window_name, str) or not window_name.strip():
            raise ValueError("window_name mora biti neprazan string")
        self.window_name = window_name
        self.stop_keys = stop_keys
        self._cv2 = cv2_module
        self._last_frame: np.ndarray | None = None
        self._closed = False
        self._window_created = False

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def last_frame(self) -> np.ndarray | None:
        """Posljednji uspješno prikazani RGB frejm, ili None ako još nije stigao."""
        return None if self._last_frame is None else self._last_frame.copy()

    def show(self, frame: np.ndarray | None) -> bool:
        """Prikazuje dati RGB frejm ili posljednji ispravan ako je ``frame`` None.

        Vraća ``False`` ako je prozor zatvoren ili je pritisnuta tipka za prekid.
        """
        if self._closed:
            return False

        if frame is not None:
            arr = np.asarray(frame)
            if arr.ndim != 3 or arr.shape[2] != 3 or arr.size == 0:
                raise ValueError("frejm mora imati oblik (visina, širina, 3)")
            if arr.dtype != np.uint8:
                arr = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
            self._last_frame = np.ascontiguousarray(arr).copy()

        if self._last_frame is not None:
            bgr = self._cv2.cvtColor(self._last_frame, self._cv2.COLOR_RGB2BGR)
            self._cv2.imshow(self.window_name, bgr)
            self._window_created = True

        key = self._cv2.waitKey(1) & 0xFF
        if key in self.stop_keys:
            return False
        return True

    def close(self) -> None:
        """Zatvara OpenCV prozor ako je bio otvoren (idempotentno)."""
        if self._closed:
            return
        self._closed = True
        if self._window_created:
            try:
                self._cv2.destroyWindow(self.window_name)
            except Exception:
                pass
            self._window_created = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FrameRatePacer:
    """Kontroliše vremenski razmak između uzastopnih frejmova."""

    def __init__(
        self,
        fps: float = DEFAULT_FPS,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.fps = _validate_fps(fps)
        self.interval = 1.0 / self.fps
        self._clock = clock
        self._sleep = sleep_fn
        self._next_deadline: float | None = None

    def wait_next(self) -> None:
        """Čeka do sljedećeg planiranog termina za obradu/prikaz frejma."""
        now = self._clock()
        if self._next_deadline is None:
            self._next_deadline = now + self.interval
            return

        remaining = self._next_deadline - now
        if remaining > 0.0:
            self._sleep(remaining)
            self._next_deadline += self.interval
        elif -remaining > self.interval:
            # Ako je obrada znatno kasnila, ne pokušavaj naglo sustizati stare frejmove.
            self._next_deadline = self._clock() + self.interval
        else:
            self._next_deadline += self.interval


def play_video_file(
    path: str | os.PathLike[str],
    *,
    fps: float | None = DEFAULT_FPS,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    window_name: str = DEFAULT_WINDOW_NAME,
    frame_processor: Callable[[np.ndarray], np.ndarray | None] | None = None,
    stop_event: threading.Event | None = None,
    display: VideoDisplay | None = None,
    max_frames: int | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep_fn: Callable[[float], None] = time.sleep,
    cv2_module=cv2,
) -> int:
    """Reprodukuje video fajl planiranom brzinom uz opcionalnu obradu frejmova.

    Vraća ukupan broj obrađenih frejmova prije završetka ili prekida.
    """
    if max_frames is not None and (
        isinstance(max_frames, bool) or not isinstance(max_frames, int) or max_frames < 0
    ):
        raise ValueError("max_frames mora biti nenegativan cijeli broj")

    owns_display = display is None
    active_display = (
        VideoDisplay(window_name, cv2_module=cv2_module)
        if display is None
        else display
    )
    processed = 0

    try:
        with VideoFileReader(path, width=width, height=height, cv2_module=cv2_module) as reader:
            effective_fps = (
                _validate_fps(fps)
                if fps is not None
                else (reader.source_fps or DEFAULT_FPS)
            )
            pacer = FrameRatePacer(effective_fps, clock=clock, sleep_fn=sleep_fn)

            while stop_event is None or not stop_event.is_set():
                if max_frames is not None and processed >= max_frames:
                    break
                frame = reader.read_frame()
                if frame is None:
                    break

                pacer.wait_next()
                output = frame_processor(frame) if frame_processor is not None else frame
                should_continue = active_display.show(output)
                processed += 1
                if not should_continue:
                    break
    finally:
        if owns_display:
            active_display.close()

    return processed