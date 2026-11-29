# Phase 1: `shop-api` Target Application

## Endpoints
| Endpoint | Method | Purpose | Fault Experiment That Uses It |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Returns service name, pod hostname, version, and uptime | Steady-state & availability prober |
| `/healthz` | `GET` | Liveness probe (`200` if `LIVE`, `500` if `dead`) | Container crash / hung app (liveness) |
| `/ready` | `GET` | Readiness probe (`200` if `READY`, `503` if `not-ready`) | Readiness / traffic-drain checks |
| `/work` | `GET` | Burns ~50 ms of CPU via SHA-256 hashing | CPU stress & HPA autoscaling |
| `/metrics` | `GET` | Prometheus text metrics (`shop_requests_total`, `shop_uptime_seconds`, `shop_ready`, `shop_live`) | Observability & request counting |
| `/chaos/crash` | `POST` | Logs a warning and exits immediately via `os._exit(1)` | Container crash |
| `/chaos/break-liveness` | `POST` | Sets `LIVE = False` so `/healthz` returns `500` | Hung app (liveness probe restart) |
| `/chaos/toggle-ready` | `POST` | Flips `READY` boolean so `/ready` returns `503` / `200` | Readiness probe / endpoint removal |

## Design Decisions

### Why Flask Runs as PID 1
The container runs `CMD ["python", "app.py"]` directly instead of a process manager or multi-worker server like `gunicorn`. Because Flask is PID 1, calling `os._exit(1)` in `POST /chaos/crash` terminates PID 1 and immediately crashes the entire container, allowing Kubernetes `restartPolicy` to detect the non-zero exit and restart it.

### Why Chaos Endpoints Are Behind `CHAOS_ENABLED`
Chaos endpoints (`/chaos/*`) are destructive by design and must never be exposed accidentally in a production-like environment. Gating them behind `CHAOS_ENABLED` (returning `403 {"error": "chaos disabled"}` when set to `"false"`) lets the same container image be deployed safely with fault injection disabled when needed.

## Image Size
- **Image:** `pranav0708/shop-api:1.0` (multi-arch: `linux/amd64`, `linux/arm64`)
- **Disk Usage / Content Size:** `210MB` disk usage (`45.2MB` content size) via multi-stage `python:3.12-slim` build.
