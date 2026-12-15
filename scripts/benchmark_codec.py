"""CLI benchmark za vlastiti JPEG-like video codec."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
import time

import cv2
import numpy as np

from codec.jpeg_like import decode_frame, encode_frame
from codec.metrics import mse, psnr


EXPECTED_SHAPE = (240, 320, 3)
RESULT_COLUMNS = (
    "quality",
    "mse",
    "psnr_db",
    "encoded_size_bytes",
    "compression_ratio",
    "reduction_percent",
    "encode_time_ms",
    "decode_time_ms",
    "encode_fps",
    "decode_fps",
    "roundtrip_fps",
    "estimated_bitrate_kbps",
)


@dataclass(frozen=True)
class BenchmarkResult:
    quality: int
    mse: float
    psnr_db: float
    encoded_size_bytes: int
    compression_ratio: float
    reduction_percent: float
    encode_time_ms: float
    decode_time_ms: float
    encode_fps: float
    decode_fps: float
    roundtrip_fps: float
    estimated_bitrate_kbps: float


def load_rgb_image(path: str | Path) -> np.ndarray:
    """Učitava PNG/JPEG sliku, pretvara BGR u RGB i zahtijeva 320 × 240."""
    image_path = Path(path)
    bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"slika se ne može učitati: {image_path}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    if rgb.shape != EXPECTED_SHAPE:
        raise ValueError(
            f"slika mora imati rezoluciju 320x240, dobijeno {rgb.shape[1]}x{rgb.shape[0]}"
        )
    return rgb


def compression_metrics(raw_size: int, encoded_size: int, fps: float) -> tuple[float, float, float]:
    """Vraća omjer kompresije, smanjenje (%) i procijenjeni bitrate (kbit/s)."""
    if raw_size <= 0 or encoded_size <= 0:
        raise ValueError("veličine frameova moraju biti pozitivne")
    if fps <= 0:
        raise ValueError("fps mora biti pozitivan")
    ratio = raw_size / encoded_size
    reduction = (1 - encoded_size / raw_size) * 100
    bitrate_kbps = encoded_size * 8 * fps / 1000
    return ratio, reduction, bitrate_kbps


def benchmark_frame(
    rgb: np.ndarray, quality: int, repeat: int, fps: float, warmup: int = 3
) -> tuple[BenchmarkResult, np.ndarray]:
    """Mjeri codec za jedan quality; disk, prikaz i metrike nisu dio tajminga."""
    if repeat < 1:
        raise ValueError("repeat mora biti najmanje 1")
    if warmup < 0:
        raise ValueError("warmup ne smije biti negativan")
    if fps <= 0:
        raise ValueError("fps mora biti pozitivan")

    for _ in range(warmup):
        decode_frame(encode_frame(rgb, quality=quality))

    encode_seconds: list[float] = []
    encoded = b""
    for _ in range(repeat):
        started = time.perf_counter()
        encoded = encode_frame(rgb, quality=quality)
        encode_seconds.append(time.perf_counter() - started)

    decode_seconds: list[float] = []
    reconstructed = np.empty_like(rgb)
    for _ in range(repeat):
        started = time.perf_counter()
        reconstructed = decode_frame(encoded)
        decode_seconds.append(time.perf_counter() - started)

    encode_ms = median(encode_seconds) * 1000
    decode_ms = median(decode_seconds) * 1000
    raw_size = rgb.nbytes
    ratio, reduction, bitrate_kbps = compression_metrics(raw_size, len(encoded), fps)
    result = BenchmarkResult(
        quality=quality,
        mse=mse(rgb, reconstructed),
        psnr_db=psnr(rgb, reconstructed),
        encoded_size_bytes=len(encoded),
        compression_ratio=ratio,
        reduction_percent=reduction,
        encode_time_ms=encode_ms,
        decode_time_ms=decode_ms,
        encode_fps=1000 / encode_ms,
        decode_fps=1000 / decode_ms,
        roundtrip_fps=1000 / (encode_ms + decode_ms),
        estimated_bitrate_kbps=bitrate_kbps,
    )
    return result, reconstructed


def _format_number(value: float) -> str:
    return "inf" if np.isinf(value) else f"{value:.2f}"


def print_results(image_path: Path, rgb: np.ndarray, repeat: int, fps: float, results: list[BenchmarkResult]) -> None:
    print(f"Slika: {image_path}")
    print(f"Rezolucija: {rgb.shape[1]}x{rgb.shape[0]} | Sirovi RGB frame: {rgb.nbytes} B")
    print(f"Ponavljanja: {repeat} | Ciljani FPS za procjenu bitratea: {fps:g}")
    print()
    headers = ("Q", "MSE", "PSNR dB", "VDCF B", "Omjer", "Smanj. %", "Enc ms", "Dec ms", "Enc FPS", "Dec FPS", "RT FPS", "Bitrate kbit/s")
    widths = (4, 12, 10, 10, 9, 10, 9, 9, 9, 9, 9, 17)
    print(" ".join(f"{header:>{width}}" for header, width in zip(headers, widths)))
    for result in results:
        values = (
            str(result.quality),
            _format_number(result.mse),
            _format_number(result.psnr_db),
            str(result.encoded_size_bytes),
            _format_number(result.compression_ratio),
            _format_number(result.reduction_percent),
            _format_number(result.encode_time_ms),
            _format_number(result.decode_time_ms),
            _format_number(result.encode_fps),
            _format_number(result.decode_fps),
            _format_number(result.roundtrip_fps),
            _format_number(result.estimated_bitrate_kbps),
        )
        print(" ".join(f"{value:>{width}}" for value, width in zip(values, widths)))
    print("Bitrate je procjena za kompletan VDCF frame; ne ukljucuje UDP/IP overhead.")


def save_results(output_dir: Path, results: list[BenchmarkResult], reconstructed_frames: list[np.ndarray]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "benchmark_results.csv").open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=RESULT_COLUMNS)
        writer.writeheader()
        for result in results:
            writer.writerow(asdict(result))
    for result, rgb in zip(results, reconstructed_frames):
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        cv2.imwrite(str(output_dir / f"reconstructed_q{result.quality}.png"), bgr)


def show_results(original: np.ndarray, results: list[BenchmarkResult], reconstructed_frames: list[np.ndarray]) -> None:
    original_bgr = cv2.cvtColor(original, cv2.COLOR_RGB2BGR)
    for result, rgb in zip(results, reconstructed_frames):
        reconstructed_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        cv2.putText(reconstructed_bgr, f"Quality {result.quality}", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.imshow(f"Original | reconstructed (Q={result.quality})", np.hstack((original_bgr, reconstructed_bgr)))
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Mjeri kvalitet i performanse vlastitog video codeca.")
    parser.add_argument("--image", required=True, help="putanja slike rezolucije 320x240")
    parser.add_argument("--qualities", nargs="+", type=int, default=[20, 50, 75, 90], help="quality faktori")
    parser.add_argument("--repeat", type=int, default=20, help="broj mjerenja po quality faktoru")
    parser.add_argument("--fps", type=float, default=15, help="FPS za procjenu bitratea")
    parser.add_argument("--show", action="store_true", help="prikaži original i rekonstrukcije")
    parser.add_argument("--output-dir", type=Path, help="direktorij za CSV i rekonstruisane PNG slike")
    return parser.parse_args()


def main() -> None:
    args = parse_arguments()
    rgb = load_rgb_image(args.image)
    results_and_frames = [benchmark_frame(rgb, quality, args.repeat, args.fps) for quality in args.qualities]
    results = [item[0] for item in results_and_frames]
    reconstructed_frames = [item[1] for item in results_and_frames]
    print_results(Path(args.image), rgb, args.repeat, args.fps, results)
    if args.output_dir:
        save_results(args.output_dir, results, reconstructed_frames)
    if args.show:
        show_results(rgb, results, reconstructed_frames)


if __name__ == "__main__":
    main()
