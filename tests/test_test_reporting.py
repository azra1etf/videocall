from pathlib import Path

from rich.console import Console

from scripts.run_tests import (
    GroupResult,
    ReportRecord,
    RunSummary,
    group_for_nodeid,
    build_final_table,
    render_html,
    render_terminal,
    run_pytest,
    write_html_report,
)


def test_known_and_unknown_modules_are_mapped_once():
    assert group_for_nodeid("tests/test_colorspace.py::test_value") == "Color Space and Chroma Subsampling"
    assert group_for_nodeid("tests\\test_zigzag.py::test_value") == "Quantization and Zigzag"
    assert group_for_nodeid("tests/test_unknown.py::test_value") == "Other Tests"


def test_group_statuses_and_counts_are_consistent():
    records = [
        ReportRecord("tests/test_colorspace.py::one", "Color Space and Chroma Subsampling", "passed", 0.1),
        ReportRecord("tests/test_colorspace.py::two", "Color Space and Chroma Subsampling", "skipped", 0.2),
        ReportRecord("tests/test_unknown.py::three", "Other Tests", "failed", 0.3, "assert <tag>"),
    ]
    summary = RunSummary(records, exit_code=1)
    groups = {group.name: group for group in summary.groups}

    assert summary.total == 3
    assert summary.passed == 1
    assert summary.skipped == 1
    assert summary.failed == 1
    assert groups["Color Space and Chroma Subsampling"].status == "PARTIAL"
    assert groups["Other Tests"].status == "FAIL"
    assert summary.overall_status == "FAIL"


def test_terminal_and_html_escape_and_include_failure_details(tmp_path: Path):
    record = ReportRecord("tests/test_unknown.py::test_<unsafe>", "Other Tests", "error", 0.1, "<failure & details>")
    summary = RunSummary([record], exit_code=1)

    terminal = render_terminal(summary)
    html = render_html(summary)
    output = write_html_report(tmp_path / "report.html", summary)

    assert "FAILURE DETAILS" in terminal
    assert "&lt;unsafe&gt;" in html
    assert "&lt;failure &amp; details&gt;" in html
    assert "Expand all" in html and "Collapse all" in html
    assert output.read_text(encoding="utf-8") == html


def test_rich_final_table_renders_in_noninteractive_console():
    summary = RunSummary([ReportRecord("tests/test_signaling.py::test_ok", "Signaling Protocol", "passed", 0.1)], exit_code=0)
    console = Console(record=True, force_terminal=False, width=100)

    console.print(build_final_table(summary))

    rendered = console.export_text()
    assert "VIDEO CALL - TEST RESULTS" in rendered
    assert "Signaling Protocol" in rendered
    assert "PASS" in rendered


def test_parametrized_instances_are_counted_once(tmp_path: Path):
    test_file = tmp_path / "test_parameterized.py"
    test_file.write_text(
        "import pytest\n@pytest.mark.parametrize('value', [1, 2, 3])\ndef test_value(value): assert value > 0\n",
        encoding="utf-8",
    )

    summary = run_pytest([str(test_file)])

    assert summary.exit_code == 0
    assert summary.total == 3
    assert summary.passed == 3
    assert len({record.nodeid for record in summary.records}) == 3


def test_fail_skip_and_setup_error_are_not_double_counted(tmp_path: Path):
    test_file = tmp_path / "test_outcomes.py"
    test_file.write_text(
        "import pytest\n"
        "def test_fail(): assert False\n"
        "@pytest.mark.skip(reason='expected')\ndef test_skip(): pass\n"
        "@pytest.fixture\ndef broken(): raise RuntimeError('setup problem')\n"
        "def test_setup_error(broken): pass\n",
        encoding="utf-8",
    )

    summary = run_pytest([str(test_file)])

    assert summary.exit_code == 1
    assert summary.total == 3
    assert summary.failed == 1
    assert summary.skipped == 1
    assert summary.errors == 1


def test_collection_error_is_reported_as_incomplete(tmp_path: Path):
    test_file = tmp_path / "test_broken_syntax.py"
    test_file.write_text("def test_broken(:\n", encoding="utf-8")

    summary = run_pytest([str(test_file)])

    assert summary.collection_errors == 1
    assert summary.incomplete
    assert summary.errors == 1
    assert summary.overall_status == "INCOMPLETE"
