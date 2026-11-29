#!/usr/bin/env python3
"""Generate HTML and Markdown resilience scorecards from ChaosLab experiment reports."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
REPORTS_DIR = PROJECT_ROOT / "reports"
TEMPLATES_DIR = SCRIPT_DIR / "templates"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scoring import (  # noqa: E402
    evaluate_scorecard,
    parse_iso_duration,
    parse_load_stats,
    to_float,
)

REPORT_NAMES = ("pod_kill", "crash", "memory", "cpu", "network")


def load_reports(reports_dir: Path) -> dict[str, Any]:
    reports: dict[str, Any] = {}
    for name in REPORT_NAMES:
        path = reports_dir / f"{name}.json"
        if not path.is_file():
            continue
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                reports[name] = data
        except (OSError, json.JSONDecodeError):
            continue
    return reports


def compute_aggregates(reports: dict[str, Any]) -> dict[str, Any]:
    recoveries: list[tuple[float, str]] = []

    pod_kill = reports.get("pod_kill")
    if isinstance(pod_kill, dict):
        tl = pod_kill.get("timeline") or {}
        d = parse_iso_duration(tl.get("start"), tl.get("recovery"))
        if d is not None and d >= 0:
            recoveries.append((d, "Pod kill"))

    crash = reports.get("crash")
    if isinstance(crash, dict):
        tl = crash.get("timeline") or {}
        d = parse_iso_duration(tl.get("liveness_injection"), tl.get("liveness_recovery"))
        if d is not None and d >= 0:
            recoveries.append((d, "Liveness probe"))

    cpu = reports.get("cpu")
    if isinstance(cpu, dict) and isinstance(cpu.get("autoscaling"), dict):
        d = to_float(cpu["autoscaling"].get("time_to_scale_out_s"))
        if d is not None and d >= 0:
            recoveries.append((round(d, 1), "HPA scale-out"))

    network = reports.get("network")
    if isinstance(network, dict):
        if isinstance(network.get("partition"), dict):
            d = to_float(network["partition"].get("time_to_restore_s"))
            if d is not None and d >= 0:
                recoveries.append((round(d, 1), "Network restore"))
        if isinstance(network.get("latency"), dict):
            d = to_float(network["latency"].get("time_to_remove_from_endpoints_s"))
            if d is not None and d >= 0:
                recoveries.append((round(d, 1), "Endpoint removal"))

    fastest = min(recoveries, key=lambda item: item[0]) if recoveries else None
    slowest = max(recoveries, key=lambda item: item[0]) if recoveries else None

    total_reqs = None
    load_failures = None
    load_rps = None
    if isinstance(cpu, dict) and isinstance(cpu.get("autoscaling"), dict):
        total_reqs, load_failures, load_rps = parse_load_stats(cpu["autoscaling"].get("load_summary"))

    return {
        "fastest_recovery": {"seconds": fastest[0], "experiment": fastest[1]} if fastest else None,
        "slowest_recovery": {"seconds": slowest[0], "experiment": slowest[1]} if slowest else None,
        "load_total_requests": total_reqs,
        "load_failures": load_failures,
        "load_rps": load_rps,
        "experiments_loaded": len(reports),
    }


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    reports = load_reports(REPORTS_DIR)
    summary = evaluate_scorecard(reports)
    aggregates = compute_aggregates(reports)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    context = {
        **summary,
        **aggregates,
        "generated_at": generated_at,
    }

    html_env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml", "j2"]),
    )
    html_out = html_env.get_template("scorecard.html.j2").render(**context)
    (REPORTS_DIR / "scorecard.html").write_text(html_out, encoding="utf-8")

    md_env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=False,
    )
    md_out = md_env.get_template("scorecard.md.j2").render(**context)
    (REPORTS_DIR / "scorecard.md").write_text(md_out, encoding="utf-8")

    pct_display = f"{summary['percentage']:.0f}" if summary["percentage"].is_integer() else f"{summary['percentage']:.1f}"
    print(
        f"Scorecard: {summary['score']}/100 ({pct_display}%) "
        f"Grade {summary['grade']} — {summary['passed_count']}/{summary['attempted_count']} checks passed"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
