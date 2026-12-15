"""Pokreće pytest jednom i prikazuje grupisani terminalski/HTML izvještaj."""

from __future__ import annotations

import argparse
from collections import OrderedDict
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import os
import sys
from typing import Iterable

import pytest
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


GROUP_MODULES = OrderedDict(
    [
        ("Project Structure", {"test_project_structure.py"}),
        ("Signaling Protocol", {"test_signaling.py"}),
        ("Registrar and User Registry", {"test_registrar.py", "test_registrar_server.py", "test_registry.py"}),
        ("Call Session Management", {"test_calls.py"}),
        ("Client Connection and Controller", {"test_client_connection.py", "test_call_controller.py", "test_client_app.py"}),
        ("Signaling Integration", {"test_call_integration.py"}),
        ("Color Space and Chroma Subsampling", {"test_colorspace.py"}),
        ("Block Processing and DCT/IDCT", {"test_blocks.py", "test_dct.py"}),
        ("Quantization and Zigzag", {"test_quantization.py", "test_zigzag.py"}),
        ("Frame Format and Compression", {"test_frame_format.py"}),
        ("Codec Integration", {"test_codec_integration.py"}),
        ("Codec Quality and Performance", {"test_metrics.py", "test_codec_quality.py", "test_codec_benchmark.py"}),
        ("Development Tools", {"test_test_reporting.py"}),
    ]
)
OTHER_GROUP = "Other Tests"


def group_for_nodeid(nodeid: str) -> str:
    """Dodjeljuje pytest node ID jednoj funkcionalnoj grupi."""
    module_name = nodeid.split("::", 1)[0].replace("\\", "/").rsplit("/", 1)[-1]
    for group, modules in GROUP_MODULES.items():
        if module_name in modules:
            return group
    return OTHER_GROUP


@dataclass
class ReportRecord:
    nodeid: str
    group: str
    status: str
    duration: float = 0.0
    detail: str = ""


@dataclass
class GroupResult:
    name: str
    records: list[ReportRecord] = field(default_factory=list)
    expected_total: int = 0

    @property
    def total(self) -> int:
        return len(self.records)

    @property
    def passed(self) -> int:
        return sum(record.status == "passed" for record in self.records)

    @property
    def failed(self) -> int:
        return sum(record.status in {"failed", "xpassed"} for record in self.records)

    @property
    def skipped(self) -> int:
        return sum(record.status in {"skipped", "xfailed"} for record in self.records)

    @property
    def errors(self) -> int:
        return sum(record.status == "error" for record in self.records)

    @property
    def duration(self) -> float:
        return sum(record.duration for record in self.records)

    @property
    def status(self) -> str:
        if self.failed or self.errors:
            return "FAIL"
        if self.skipped:
            return "PARTIAL" if self.passed else "SKIP"
        return "PASS" if self.passed else "PARTIAL"


@dataclass
class RunSummary:
    records: list[ReportRecord]
    exit_code: int
    incomplete: bool = False
    collection_errors: int = 0
    expected_totals: dict[str, int] = field(default_factory=dict)

    @property
    def groups(self) -> list[GroupResult]:
        by_name = OrderedDict((name, GroupResult(name, expected_total=self.expected_totals.get(name, 0))) for name in GROUP_MODULES)
        by_name[OTHER_GROUP] = GroupResult(OTHER_GROUP)
        for record in self.records:
            by_name.setdefault(record.group, GroupResult(record.group, expected_total=self.expected_totals.get(record.group, 0))).records.append(record)
        return [group for group in by_name.values() if group.total or group.expected_total]

    @property
    def total(self) -> int:
        return len(self.records)

    @property
    def passed(self) -> int:
        return sum(group.passed for group in self.groups)

    @property
    def failed(self) -> int:
        return sum(group.failed for group in self.groups)

    @property
    def skipped(self) -> int:
        return sum(group.skipped for group in self.groups)

    @property
    def errors(self) -> int:
        return sum(group.errors for group in self.groups)

    @property
    def duration(self) -> float:
        return sum(group.duration for group in self.groups)

    @property
    def overall_status(self) -> str:
        if self.incomplete or self.collection_errors or self.exit_code not in {0, 1}:
            return "INCOMPLETE"
        if self.failed or self.errors or self.exit_code != 0:
            return "FAIL"
        if self.skipped:
            return "PARTIAL"
        return "PASS" if self.total else "INCOMPLETE"


class ReportingPlugin:
    """Prikuplja pytest reportove bez oslanjanja na terminalski tekst."""

    def __init__(self, on_update=None) -> None:
        self.records: dict[str, ReportRecord] = {}
        self.durations: dict[str, float] = {}
        self.collection_errors = 0
        self.exit_code = 0
        self.incomplete = False
        self.expected_totals: dict[str, int] = {}
        self.on_update = on_update

    def _notify(self) -> None:
        if self.on_update:
            self.on_update(self.summary())

    def _record(self, nodeid: str, status: str, detail: str = "") -> None:
        existing = self.records.get(nodeid)
        if existing is None:
            self.records[nodeid] = ReportRecord(nodeid, group_for_nodeid(nodeid), status, detail=detail)
            return
        priority = {"passed": 0, "skipped": 1, "xfailed": 1, "failed": 2, "xpassed": 2, "error": 3}
        if priority[status] >= priority[existing.status]:
            existing.status = status
            if detail:
                existing.detail = detail

    @staticmethod
    def _detail(report: pytest.TestReport | pytest.CollectReport) -> str:
        return str(report.longrepr) if report.longrepr else ""

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self.durations[report.nodeid] = self.durations.get(report.nodeid, 0.0) + report.duration
        was_xfail = bool(getattr(report, "wasxfail", False))
        if report.when in {"setup", "teardown"} and report.failed:
            self._record(report.nodeid, "error", self._detail(report))
        elif report.when == "setup" and report.skipped:
            self._record(report.nodeid, "xfailed" if was_xfail else "skipped", self._detail(report))
        elif report.when == "call":
            if report.failed:
                self._record(report.nodeid, "xpassed" if was_xfail else "failed", self._detail(report))
            elif report.skipped:
                self._record(report.nodeid, "xfailed" if was_xfail else "skipped", self._detail(report))
            else:
                self._record(report.nodeid, "xpassed" if was_xfail else "passed", self._detail(report))
        self._notify()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        for item in session.items:
            group = group_for_nodeid(item.nodeid)
            self.expected_totals[group] = self.expected_totals.get(group, 0) + 1
        self._notify()

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.failed:
            nodeid = report.nodeid or "<collection>"
            self.collection_errors += 1
            self.incomplete = True
            self._record(f"{nodeid} [collection]", "error", self._detail(report))
            self._notify()

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        self.exit_code = int(exitstatus)
        if self.exit_code in {2, 3, 4, 5}:
            self.incomplete = True
        for nodeid, record in self.records.items():
            record.duration = self.durations.get(nodeid, 0.0)
        self._notify()

    def summary(self) -> RunSummary:
        return RunSummary(
            list(self.records.values()),
            self.exit_code,
            self.incomplete,
            self.collection_errors,
            self.expected_totals,
        )


def run_pytest(pytest_args: Iterable[str] | None = None, on_update=None) -> RunSummary:
    """Pokreće pytest jedanput s reporting pluginom i vraća strukturirani rezultat."""
    plugin = ReportingPlugin(on_update)
    arguments = ["-p", "no:terminal"]
    if pytest_args:
        arguments.extend(pytest_args)
    exit_code = pytest.main(arguments, plugins=[plugin])
    if plugin.exit_code == 0:
        plugin.exit_code = int(exit_code)
    return plugin.summary()


def _colour(text: str, status: str, enabled: bool) -> str:
    if not enabled:
        return text
    code = {"PASS": "32", "FAIL": "31", "ERROR": "31", "SKIP": "33", "PARTIAL": "33", "INCOMPLETE": "33"}.get(status)
    return f"\033[{code}m{text}\033[0m" if code else text


def render_terminal(summary: RunSummary, use_colour: bool = False) -> str:
    """Vraća poravnati terminalski izvještaj za jedan pytest rezultat."""
    name_width = max(34, *(len(group.name) for group in summary.groups))
    lines = [
        "=" * 76,
        "VIDEO CALL - TEST RESULTS",
        "=" * 76,
        f"{'Test group':<{name_width}}  Total  Pass  Fail  Skip  Error  Time(s)  Status",
        "-" * (name_width + 46),
    ]
    for group in summary.groups:
        status = _colour(group.status, group.status, use_colour)
        lines.append(
            f"{group.name:<{name_width}}  {group.total:>5}  {group.passed:>4}  "
            f"{group.failed:>4}  {group.skipped:>4}  {group.errors:>5}  "
            f"{group.duration:>7.2f}  {status}"
        )
    lines.extend(
        [
            "-" * (name_width + 46),
            "TOTAL:",
            f"  Passed: {summary.passed}",
            f"  Failed: {summary.failed}",
            f"  Skipped: {summary.skipped}",
            f"  Errors: {summary.errors}",
            f"  Duration: {summary.duration:.2f}s",
            f"  Pytest exit code: {summary.exit_code}",
        ]
    )
    if summary.overall_status == "PASS":
        result = "RESULT: ALL TESTS PASSED"
    elif summary.overall_status == "PARTIAL":
        result = "RESULT: TESTS COMPLETED WITH SKIPS"
    elif summary.overall_status == "INCOMPLETE":
        result = "RESULT: TEST RUN INCOMPLETE"
    else:
        result = "RESULT: TEST FAILURES DETECTED"
    lines.append(_colour(result, summary.overall_status, use_colour))
    failures = [record for record in summary.records if record.status in {"failed", "error", "xpassed"}]
    if failures:
        lines.extend(["", "FAILURE DETAILS:"])
        for record in failures:
            lines.append(f"- [{record.group}] {record.status.upper()}: {record.nodeid}")
            if record.detail:
                lines.append(f"  {record.detail}")
    lines.append("=" * 76)
    return "\n".join(lines)


def _status_class(status: str) -> str:
    return {"PASS": "pass", "FAIL": "fail", "SKIP": "skip", "PARTIAL": "skip", "INCOMPLETE": "skip"}.get(status, "fail")


def render_html(summary: RunSummary) -> str:
    """Generiše samostalan, HTML-escaped izvještaj bez vanjskih resursa."""
    total = max(summary.total, 1)
    segments = (("pass", summary.passed), ("fail", summary.failed + summary.errors), ("skip", summary.skipped))
    chart = "".join(f'<span class="{kind}" style="width:{count / total * 100:.2f}%"></span>' for kind, count in segments if count)
    group_html = []
    for group in summary.groups:
        status_class = _status_class(group.status)
        open_attribute = " open" if group.status == "FAIL" else ""
        records = "".join(
            "<tr>"
            f"<td>{escape(record.status.upper())}</td><td><code>{escape(record.nodeid)}</code></td>"
            f"<td>{record.duration:.3f}</td><td><pre>{escape(record.detail)}</pre></td>"
            "</tr>"
            for record in group.records
        )
        group_html.append(
            f'<details class="group {status_class}"{open_attribute}>'
            f'<summary><span>{escape(group.name)}</span><span class="badge {status_class}">{escape(group.status)}</span>'
            f'<span>{group.total} total · {group.passed} pass · {group.failed} fail · {group.skipped} skip · {group.errors} error · {group.duration:.2f}s</span></summary>'
            '<div class="detail"><table><thead><tr><th>Status</th><th>Node ID</th><th>Time (s)</th><th>Details</th></tr></thead>'
            f'<tbody>{records}</tbody></table></div></details>'
        )
    overall_class = _status_class(summary.overall_status)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Call - Automated Test Report</title>
<style>
body{{margin:0;background:#f1f5f9;color:#172033;font:14px system-ui,sans-serif}}main{{max-width:1100px;margin:auto;padding:28px}}header{{background:#172a46;color:#fff;padding:24px;border-radius:10px}}h1{{margin:0 0 8px}}.summary{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:18px 0}}.card{{background:#fff;padding:14px;border-radius:8px;border-left:5px solid #64748b}}.card strong{{font-size:22px;display:block}}.chart{{display:flex;height:18px;background:#dbe3ed;border-radius:9px;overflow:hidden}}.chart .pass,.badge.pass{{background:#16803a}}.chart .fail,.badge.fail{{background:#c0392b}}.chart .skip,.badge.skip{{background:#b7791f}}.controls{{margin:18px 0}}button{{padding:8px 12px;margin-right:8px}}details{{background:#fff;border:1px solid #d6dee8;border-left:5px solid #64748b;border-radius:7px;margin:10px 0}}details.pass{{border-left-color:#16803a}}details.fail{{border-left-color:#c0392b}}details.skip{{border-left-color:#b7791f}}summary{{display:flex;gap:16px;align-items:center;justify-content:space-between;padding:13px;cursor:pointer}}.badge{{color:white;padding:3px 7px;border-radius:4px;font-size:12px;font-weight:700}}.detail{{overflow:auto;padding:0 13px 13px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:8px;text-align:left;border-top:1px solid #d6dee8;vertical-align:top}}code,pre{{white-space:pre-wrap;word-break:break-word;margin:0;font:12px ui-monospace,monospace}}@media(max-width:700px){{main{{padding:12px}}summary{{display:block}}summary>*{{display:block;margin:5px 0}}}}
</style></head><body><main><header><h1>Video Call - Automated Test Report</h1><div>Overall status: <strong>{escape(summary.overall_status)}</strong> · pytest exit code: {summary.exit_code}</div></header>
<section class="summary"><div class="card"><strong>{summary.total}</strong>Total tests</div><div class="card"><strong>{summary.passed}</strong>Passed</div><div class="card"><strong>{summary.failed}</strong>Failed</div><div class="card"><strong>{summary.skipped}</strong>Skipped</div><div class="card"><strong>{summary.errors}</strong>Errors</div><div class="card"><strong>{summary.duration:.2f}s</strong>Duration</div></section>
<div class="chart" aria-label="Test result distribution">{chart}</div><div class="controls"><button onclick="document.querySelectorAll('details').forEach(x=>x.open=true)">Expand all</button><button onclick="document.querySelectorAll('details').forEach(x=>x.open=false)">Collapse all</button></div>{''.join(group_html)}</main></body></html>"""


def write_html_report(path: str | Path, summary: RunSummary) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(summary), encoding="utf-8")
    return output


def _rich_status(status: str) -> Text:
    styles = {"PASS": "bold green", "FAIL": "bold red", "ERROR": "bold red", "SKIP": "bold yellow", "PARTIAL": "bold yellow", "WAITING": "dim", "RUNNING": "bold blue", "INCOMPLETE": "bold yellow"}
    return Text(status, style=styles.get(status, "white"))


def _live_group_status(group: GroupResult) -> str:
    if group.total == 0:
        return "WAITING"
    if group.failed or group.errors:
        return "FAIL"
    if group.total < group.expected_total:
        return "RUNNING"
    return group.status


def build_live_renderable(summary: RunSummary, progress: Progress) -> Panel:
    table = Table(title="[bold]VIDEO CALL[/bold]\nAutomated Test Suite", expand=True)
    for header in ("Group", "Total", "Done", "Passed", "Failed", "Skipped", "Status"):
        if header == "Group":
            table.add_column(header, min_width=28, no_wrap=True, overflow="ellipsis")
        else:
            table.add_column(header, justify="right", no_wrap=True)
    for group in summary.groups:
        status = _live_group_status(group)
        table.add_row(group.name, str(group.expected_total), str(group.total), str(group.passed), str(group.failed), str(group.skipped), _rich_status(status))
    completed = summary.total
    expected = sum(summary.expected_totals.values())
    text = Text(f"Completed: {completed}/{expected}   Passed: {summary.passed}   Failed: {summary.failed}   Elapsed: {summary.duration:.2f}s", style="bold")
    return Panel(Group(progress, table, text), border_style="blue", title="Live test execution")


def build_final_table(summary: RunSummary, compact: bool = False) -> Table:
    table = Table(title="VIDEO CALL - TEST RESULTS", expand=True)
    headers = ("Group", "Tot", "Pass", "Fail", "Skip", "Err", "Stat") if compact else ("Group", "Total", "Passed", "Failed", "Skipped", "Errors", "Duration", "Status")
    for header in headers:
        if header == "Group":
            table.add_column(header, min_width=20 if compact else 28, no_wrap=True, overflow="ellipsis")
        else:
            table.add_column(header, justify="right", no_wrap=True)
    for group in summary.groups:
        values = (group.name, str(group.total), str(group.passed), str(group.failed), str(group.skipped), str(group.errors))
        if not compact:
            values += (f"{group.duration:.2f}s",)
        table.add_row(*values, _rich_status(group.status))
    return table


def print_rich_report(console: Console, summary: RunSummary) -> None:
    console.print(build_final_table(summary, compact=console.width < 100))
    messages = {
        "PASS": ("ALL TESTS PASSED", "green"),
        "PARTIAL": ("TESTS COMPLETED WITH SKIPS", "yellow"),
        "FAIL": ("TEST FAILURES DETECTED", "red"),
        "INCOMPLETE": ("TEST RUN INCOMPLETE", "yellow"),
    }
    title, style = messages[summary.overall_status]
    body = f"Total: {summary.total}\nPassed: {summary.passed}\nFailed: {summary.failed}\nSkipped: {summary.skipped}\nErrors: {summary.errors}\nDuration: {summary.duration:.2f}s\nPytest exit code: {summary.exit_code}"
    console.print(Panel(body, title=title, border_style=style))
    for record in summary.records:
        if record.status in {"failed", "error", "xpassed"}:
            console.print(Panel(record.detail or "No details available.", title=f"[{record.group}] {record.status.upper()} - {record.nodeid}", border_style="red"))


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pokreće pytest s grupisanim izvještajem.")
    parser.add_argument("--html-report", help="putanja samostalnog HTML izvještaja")
    parser.add_argument("--no-color", action="store_true", help="onemogući ANSI boje u terminalu")
    return parser.parse_args()


def main() -> int:
    args = parse_arguments()
    no_colour = args.no_color or bool(os.environ.get("NO_COLOR"))
    console = Console(no_color=no_colour)
    if console.is_terminal and not no_colour:
        progress = Progress(TextColumn("[progress.description]{task.description}"), BarColumn(), TaskProgressColumn(), TimeElapsedColumn(), console=console)
        task = progress.add_task("Running tests", total=1)
        with Live(console=console, refresh_per_second=8) as live:
            def update(summary: RunSummary) -> None:
                expected = sum(summary.expected_totals.values())
                progress.update(task, total=max(expected, 1), completed=summary.total)
                live.update(build_live_renderable(summary, progress))

            summary = run_pytest(on_update=update)
            update(summary)
    else:
        summary = run_pytest()
    print_rich_report(console, summary)
    if args.html_report:
        output = write_html_report(args.html_report, summary)
        console.print(f"HTML report: {output}")
    return summary.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
