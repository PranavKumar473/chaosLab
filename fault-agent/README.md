# `chaoslab-fault-agent`

Custom Alpine-based fault injection container (`pranav0708/fault-agent:1.0`) for ChaosLab Kubernetes resilience experiments.

## Modes

| Mode | Simulates | Key Environment Variables | Expected Exit Code | Required Capability |
| :--- | :--- | :--- | :--- | :--- |
| `cpu` | Sustained CPU saturation (HPA scale-out) | `DURATION` (`60`), `CPU_WORKERS` (`2`), `CPU_LOAD` (`100`) | `0` | None |
| `memory` | Unbounded memory leak leading to OOMKill | *(none)* | `137` (`SIGKILL` / OOM) | None |
| `load` | High-concurrency HTTP traffic spike | `TARGET_URL`, `DURATION` (`60`), `CONCURRENCY` (`20`) | `0` | None |
| `crash` | Delayed process crash | `CRASH_AFTER` (`10`) | `1` | None |
| `net-delay` | High-latency network link (`tc netem`) | `IFACE` (`eth0`), `DELAY_MS` (`1500`), `DURATION` (`60`) | `0` (`3` if missing cap) | `NET_ADMIN` |
| `net-loss` | Packet loss on network link (`tc netem`) | `IFACE` (`eth0`), `LOSS_PCT` (`50`), `DURATION` (`60`) | `0` (`3` if missing cap) | `NET_ADMIN` |
| `idle` | Long-lived prober pod for `kubectl exec` | *(none)* | Runs indefinitely | None |
| `list` | Prints usage table | *(none)* | `0` | None |
