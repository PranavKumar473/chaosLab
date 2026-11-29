"""Resilience scoring rubric for ChaosLab Kubernetes fault injection reports."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable, Optional

EvaluatorResult = tuple[Optional[bool], str, Optional[str]]
Evaluator = Callable[[dict[str, Any]], EvaluatorResult]
CheckDef = tuple[str, str, str, int, Evaluator]

TOTAL_POSSIBLE = 100

GRADE_BANDS: list[tuple[int, str, str]] = [
    (90, "A", "Production-grade resilience"),
    (75, "B", "Resilient with minor gaps"),
    (60, "C", "Partially resilient"),
    (0, "D", "Needs hardening"),
]

MECHANISMS: list[dict[str, str]] = [
    {
        "fault": "Pod failure",
        "mechanism": "ReplicaSet controller",
        "demonstrates": "Detects missing pod and reconciles back to 3 ready replicas automatically",
    },
    {
        "fault": "Container crash (PID 1 exit)",
        "mechanism": "kubelet restartPolicy: Always",
        "demonstrates": "Immediately restarts exited container in place without deleting the pod",
    },
    {
        "fault": "Hung application",
        "mechanism": "HTTP liveness probe (/healthz)",
        "demonstrates": "Kills and restarts unresponsive containers after 3 consecutive probe failures",
    },
    {
        "fault": "Memory exhaustion",
        "mechanism": "cgroup memory limit + OOM killer (137)",
        "demonstrates": "Kills only the offending pod with CrashLoopBackOff; blast radius contained",
    },
    {
        "fault": "CPU saturation & load spike",
        "mechanism": "CFS CPU quota throttle + HPA (autoscaling/v2)",
        "demonstrates": "Throttles noisy neighbours without killing them; scales replicas out and back in",
    },
    {
        "fault": "Network partition & latency",
        "mechanism": "Calico NetworkPolicy + readiness probe (/ready)",
        "demonstrates": "Enforces ingress isolation; removes slow pods from endpoints without unnecessary restarts",
    },
]


def to_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_iso_duration(start_iso: Any, end_iso: Any) -> Optional[float]:
    if not start_iso or not end_iso:
        return None
    try:
        t0 = datetime.fromisoformat(str(start_iso).replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(str(end_iso).replace("Z", "+00:00"))
        return round((t1 - t0).total_seconds(), 1)
    except (TypeError, ValueError):
        return None


def extract_load_summary_text(load_summary: Any) -> str:
    if isinstance(load_summary, dict):
        if "detail" in load_summary and load_summary["detail"]:
            return str(load_summary["detail"])
        return " ".join(f"{k}={v}" for k, v in load_summary.items())
    if load_summary is None:
        return ""
    return str(load_summary)


def parse_load_stats(load_summary: Any) -> tuple[Optional[int], Optional[int], Optional[float]]:
    text = extract_load_summary_text(load_summary)
    total_m = re.search(r"total\s*=\s*(\d+)", text)
    fail_m = re.search(r"failures\s*=\s*(\d+)", text)
    rps_m = re.search(r"requests_per_sec\s*=\s*([\d.]+)", text)
    total = int(total_m.group(1)) if total_m else None
    failures = int(fail_m.group(1)) if fail_m else None
    rps = float(rps_m.group(1)) if rps_m else None
    return total, failures, rps


def _eval_pod_failure(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("pod_kill")
    if not isinstance(data, dict):
        return None, "pod_kill.json missing", None
    killed_pod = data.get("killed_pod")
    new_pods = data.get("new_pods") or []
    passed = (
        data.get("result") == "passed"
        and bool(killed_pod)
        and isinstance(new_pods, list)
        and killed_pod not in new_pods
    )
    timeline = data.get("timeline") or {}
    dur = parse_iso_duration(timeline.get("start"), timeline.get("recovery"))
    metric = f"{dur:.1f}s recovery" if dur is not None else "replaced"
    detail = (
        f"Killed {killed_pod}; ReplicaSet replaced it ({len(new_pods)} pods ready)"
        if passed
        else f"Pod replacement check failed for {killed_pod or 'unknown'}"
    )
    return passed, detail, metric


def _eval_container_crash(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("crash")
    if not isinstance(data, dict):
        return None, "crash.json missing", None
    crash_test = data.get("crash_test") or {}
    before = to_int(crash_test.get("restarts_before"))
    after = to_int(crash_test.get("restarts_after"))
    passed = (
        data.get("result") == "passed"
        and before is not None
        and after is not None
        and after > before
    )
    metric = f"{before}→{after} restarts" if before is not None and after is not None else None
    pod = crash_test.get("pod", "unknown")
    detail = (
        f"Pod {pod} restarted after PID 1 exit ({before}→{after})"
        if passed
        else f"Crash restart did not increment on {pod}"
    )
    return passed, detail, metric


def _eval_liveness_recovery(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("crash")
    if not isinstance(data, dict):
        return None, "crash.json missing", None
    live_test = data.get("liveness_test") or {}
    before = to_int(live_test.get("restarts_before"))
    after = to_int(live_test.get("restarts_after"))
    passed = before is not None and after is not None and after > before
    timeline = data.get("timeline") or {}
    dur = parse_iso_duration(timeline.get("liveness_injection"), timeline.get("liveness_recovery"))
    metric = f"{dur:.1f}s liveness recovery" if dur is not None else (
        f"{before}→{after} restarts" if before is not None and after is not None else None
    )
    pod = live_test.get("pod", "unknown")
    detail = (
        f"Liveness probe restarted hung pod {pod} ({before}→{after})"
        if passed
        else f"Liveness probe restart did not trigger on {pod}"
    )
    return passed, detail, metric


def _eval_memory_oom(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("memory")
    if not isinstance(data, dict):
        return None, "memory.json missing", None
    exit_code = to_int(data.get("exit_code"))
    app_before = to_int(data.get("app_restarts_before"))
    app_after = to_int(data.get("app_restarts_after"))
    hog_restarts = to_int(data.get("hog_restart_count"))
    passed = (
        data.get("result") == "passed"
        and exit_code == 137
        and app_before is not None
        and app_after is not None
        and app_after == app_before
    )
    metric = (
        f"exit {exit_code}, {hog_restarts} restarts"
        if exit_code is not None and hog_restarts is not None
        else None
    )
    detail = (
        f"Offending pod OOMKilled (exit 137); shop-api restarts unchanged ({app_before}→{app_after})"
        if passed
        else f"Memory OOM containment check failed (exit={exit_code}, app restarts {app_before}→{app_after})"
    )
    return passed, detail, metric


def _eval_cpu_throttle(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("cpu")
    if not isinstance(data, dict) or not isinstance(data.get("noisy_neighbour"), dict):
        return None, "cpu.json missing noisy_neighbour section", None
    nn = data["noisy_neighbour"]
    cpu_m = to_int(nn.get("observed_cpu_millicores"))
    limit_m = to_int(nn.get("cpu_limit_millicores")) or 500
    restarts = to_int(nn.get("restart_count"))
    nr_throttled = to_int(nn.get("nr_throttled"))
    passed = (
        cpu_m is not None
        and cpu_m <= 600
        and restarts is not None
        and restarts == 0
    )
    metric = (
        f"{cpu_m}m / {limit_m}m limit, nr_throttled={nr_throttled if nr_throttled is not None else 0}"
        if cpu_m is not None
        else None
    )
    detail = (
        f"Noisy neighbour held to {cpu_m}m (limit {limit_m}m) with 0 restarts"
        if passed
        else f"CPU throttling check failed (observed={cpu_m}m, restarts={restarts})"
    )
    return passed, detail, metric


def _eval_cpu_autoscale(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("cpu")
    if not isinstance(data, dict) or not isinstance(data.get("autoscaling"), dict):
        return None, "cpu.json missing autoscaling section", None
    auto = data["autoscaling"]
    baseline = to_int(auto.get("baseline_replicas"))
    peak = to_int(auto.get("peak_replicas"))
    scale_in_s = to_float(auto.get("time_to_scale_in_s"))
    _, failures, _ = parse_load_stats(auto.get("load_summary"))
    scaled_back = scale_in_s is not None and scale_in_s >= 0 and data.get("result") == "passed"
    passed = (
        baseline is not None
        and peak is not None
        and peak > baseline
        and failures == 0
        and scaled_back
    )
    metric = (
        f"{baseline}→{peak}, {failures if failures is not None else '?'} failures"
        if baseline is not None and peak is not None
        else None
    )
    detail = (
        f"HPA scaled {baseline}→{peak} replicas under load and returned to {baseline} ({scale_in_s:.1f}s)"
        if passed and scale_in_s is not None
        else f"Autoscaling check failed (baseline={baseline}, peak={peak}, failures={failures})"
    )
    return passed, detail, metric


def _eval_network_resilience(reports: dict[str, Any]) -> EvaluatorResult:
    data = reports.get("network")
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("partition"), dict)
        or not isinstance(data.get("latency"), dict)
    ):
        return None, "network.json missing partition or latency section", None
    part = data["partition"]
    lat = data["latency"]
    restore_s = to_float(part.get("time_to_restore_s"))
    r_before = to_int(lat.get("restarts_before"))
    r_after = to_int(lat.get("restarts_after"))
    passed = (
        restore_s is not None
        and restore_s > 0
        and r_before is not None
        and r_after is not None
        and r_before == r_after
    )
    metric = "blocked+restored; latency pod stayed up" if passed else f"restore={restore_s}s; restarts {r_before}→{r_after}"
    detail = (
        f"Partition restored in {restore_s:.1f}s; latency pod stayed up (restarts {r_before}→{r_after})"
        if passed and restore_s is not None
        else "Network resilience verification failed"
    )
    return passed, detail, metric


CHECKS: list[CheckDef] = [
    ("pod_failure", "Pod Failure", "Pod kill & ReplicaSet replacement", 15, _eval_pod_failure),
    ("container_crash", "Container Crash", "PID 1 crash & kubelet restart", 15, _eval_container_crash),
    ("liveness_recovery", "Container Crash", "Hung app liveness probe restart", 15, _eval_liveness_recovery),
    ("memory_oom", "Memory Stress", "OOMKill containment (exit 137)", 15, _eval_memory_oom),
    ("cpu_throttle", "CPU Stress", "Noisy-neighbour CFS throttling", 10, _eval_cpu_throttle),
    ("cpu_autoscale", "CPU Stress", "HPA scale-out & scale-in under load", 15, _eval_cpu_autoscale),
    ("network_resilience", "Network Failure", "NetworkPolicy partition & latency isolation", 15, _eval_network_resilience),
]


def grade_for_percentage(pct: float) -> tuple[str, str]:
    for threshold, letter, label in GRADE_BANDS:
        if pct >= threshold:
            return letter, label
    return "D", "Needs hardening"


def evaluate_scorecard(reports: dict[str, Any]) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    score = 0
    attempted_weight = 0
    passed_count = 0
    attempted_count = 0

    for check_id, category, label, weight, evaluator in CHECKS:
        passed, detail, metric = evaluator(reports)
        if passed is None:
            status = "NOT RUN"
            earned = 0
        elif passed:
            status = "PASS"
            earned = weight
            score += weight
            attempted_weight += weight
            passed_count += 1
            attempted_count += 1
        else:
            status = "FAIL"
            earned = 0
            attempted_weight += weight
            attempted_count += 1

        results.append(
            {
                "id": check_id,
                "category": category,
                "label": label,
                "weight": weight,
                "earned": earned,
                "status": status,
                "detail": detail,
                "metric": metric or "—",
            }
        )

    pct = round((score / attempted_weight) * 100, 1) if attempted_weight > 0 else 0.0
    grade, grade_label = grade_for_percentage(pct)

    return {
        "score": score,
        "total_possible": TOTAL_POSSIBLE,
        "attempted_weight": attempted_weight,
        "percentage": pct,
        "grade": grade,
        "grade_label": grade_label,
        "passed_count": passed_count,
        "attempted_count": attempted_count,
        "total_checks": len(CHECKS),
        "checks": results,
        "mechanisms": MECHANISMS,
    }
