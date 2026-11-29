import hashlib
import json
import os
import socket
import sys
import threading
import time
from datetime import datetime, timezone

from flask import Flask, Response, jsonify, request

app = Flask(__name__)

# Global application state
READY = True
LIVE = True
START_TIME = time.time()
REQUEST_COUNTS = {}
_STATE_LOCK = threading.Lock()


def get_pod_name() -> str:
    return os.environ.get("HOSTNAME") or socket.gethostname()


def get_version() -> str:
    return os.environ.get("APP_VERSION", "1.0")


def is_chaos_enabled() -> bool:
    return os.environ.get("CHAOS_ENABLED", "true").lower() == "true"


def log_json(level: str, **fields) -> None:
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "pod": get_pod_name(),
        **fields,
    }
    print(json.dumps(entry), flush=True)


def make_payload(**extra) -> dict:
    return {
        "pod": get_pod_name(),
        "version": get_version(),
        **extra,
    }


@app.after_request
def record_and_log(response: Response) -> Response:
    path = request.path
    with _STATE_LOCK:
        REQUEST_COUNTS[path] = REQUEST_COUNTS.get(path, 0) + 1
    log_json(
        "INFO",
        method=request.method,
        path=path,
        status=response.status_code,
    )
    return response


@app.get("/")
def index():
    uptime = round(time.time() - START_TIME, 3)
    return jsonify(
        make_payload(
            service="shop-api",
            uptime_seconds=uptime,
        )
    ), 200


@app.get("/healthz")
def healthz():
    if LIVE:
        return jsonify(make_payload(status="alive")), 200
    return jsonify(make_payload(status="dead")), 500


@app.get("/ready")
def ready():
    if READY:
        return jsonify(make_payload(status="ready")), 200
    return jsonify(make_payload(status="not-ready")), 503


@app.get("/work")
def work():
    deadline = time.perf_counter() + 0.05  # ~50 ms CPU burn
    payload = b"chaoslab-cpu-work"
    while time.perf_counter() < deadline:
        payload = hashlib.sha256(payload).digest()
    return jsonify(make_payload(status="done")), 200


@app.get("/metrics")
def metrics():
    uptime = round(time.time() - START_TIME, 3)
    with _STATE_LOCK:
        counts_snapshot = dict(REQUEST_COUNTS)
    lines = [
        "# HELP shop_requests_total Total HTTP requests per endpoint",
        "# TYPE shop_requests_total counter",
    ]
    for endpoint, count in sorted(counts_snapshot.items()):
        lines.append(f'shop_requests_total{{endpoint="{endpoint}"}} {count}')
    lines.extend([
        "# HELP shop_uptime_seconds Application uptime in seconds",
        "# TYPE shop_uptime_seconds gauge",
        f"shop_uptime_seconds {uptime}",
        "# HELP shop_ready Readiness state (1=ready, 0=not-ready)",
        "# TYPE shop_ready gauge",
        f"shop_ready {1 if READY else 0}",
        "# HELP shop_live Liveness state (1=alive, 0=dead)",
        "# TYPE shop_live gauge",
        f"shop_live {1 if LIVE else 0}",
    ])
    return Response("\n".join(lines) + "\n", mimetype="text/plain; version=0.0.4; charset=utf-8")


@app.post("/chaos/crash")
def chaos_crash():
    if not is_chaos_enabled():
        return jsonify(make_payload(error="chaos disabled")), 403
    log_json("WARNING", method="POST", path="/chaos/crash", status=200, message="Injecting process crash via os._exit(1)")
    sys.stdout.flush()
    os._exit(1)


@app.post("/chaos/break-liveness")
def chaos_break_liveness():
    global LIVE
    if not is_chaos_enabled():
        return jsonify(make_payload(error="chaos disabled")), 403
    LIVE = False
    return jsonify(make_payload(live=LIVE)), 200


@app.post("/chaos/toggle-ready")
def chaos_toggle_ready():
    global READY
    if not is_chaos_enabled():
        return jsonify(make_payload(error="chaos disabled")), 403
    READY = not READY
    return jsonify(make_payload(ready=READY)), 200


if __name__ == "__main__":
    import logging

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, threaded=True)
