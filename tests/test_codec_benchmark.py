from pathlib import Path

import pytest
from rich.console import Console

from scripts.benchmark_codec import BenchmarkResult, benchmark_frame, compression_metrics, load_rgb_image, print_results


FIXTURE = Path(__file__).parent / "fixtures" / "reference_image.png"


def test_load_reference_image_returns_expected_rgb_frame():
    image = load_rgb_image(FIXTURE)
    assert image.shape == (240, 320, 3)
    assert str(image.dtype) == "uint8"


def test_compression_metrics_follow_specification():
    ratio, reduction, bitrate = compression_metrics(230400, 57600, 15)
    assert ratio == pytest.approx(4.0)
    assert reduction == pytest.approx(75.0)
    assert bitrate == pytest.approx(6912.0)


@pytest.mark.parametrize("raw_size, encoded_size, fps", [(0, 1, 15), (1, 0, 15), (1, 1, 0)])
def test_compression_metrics_reject_invalid_values(raw_size, encoded_size, fps):
    with pytest.raises(ValueError):
        compression_metrics(raw_size, encoded_size, fps)


def test_benchmark_frame_returns_valid_measurements_without_timing_thresholds():
    image = load_rgb_image(FIXTURE)
    result, reconstructed = benchmark_frame(image, quality=75, repeat=1, fps=15, warmup=0)

    assert result.quality == 75
    assert result.encoded_size_bytes > 0
    assert result.compression_ratio > 0
    assert result.encode_time_ms > 0
    assert result.decode_time_ms > 0
    assert result.estimated_bitrate_kbps > 0
    assert reconstructed.shape == image.shape
    assert reconstructed.dtype == image.dtype


def test_rich_benchmark_presentation_keeps_existing_result_values():
    image = load_rgb_image(FIXTURE)
    result = BenchmarkResult(75, 12.0, 37.3, 1234, 186.7, 99.4, 1.2, 0.8, 833.3, 1250.0, 500.0, 148.08)
    console = Console(record=True, force_terminal=False, width=120)

    print_results(FIXTURE, image, 20, 15, [result], console)

    rendered = console.export_text()
    assert "Quality and Compression" in rendered
    assert "Processing Performance" in rendered
    assert "1234" in rendered
