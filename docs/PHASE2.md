# Phase 2: `fault-agent` Image

## Fault Modes
| Mode | What It Simulates | Key Env Vars | Exit Code |
| :--- | :--- | :--- | :--- |
| `cpu` | Sustained CPU saturation to trigger HPA scale-out | `DURATION`, `CPU_WORKERS`, `CPU_LOAD` | `0` |
| `memory` | Unbounded memory growth triggering cgroup OOMKill | *(none)* | `137` |
| `load` | High-concurrency HTTP request flood against `shop-api` | `TARGET_URL`, `DURATION`, `CONCURRENCY` | `0` |
| `crash` | Process crash after a short delay | `CRASH_AFTER` | `1` |
| `net-delay` | High-latency network link via `tc netem` | `IFACE`, `DELAY_MS`, `DURATION` | `0` (`3` without `NET_ADMIN`) |
| `net-loss` | Packet loss on network link via `tc netem` | `IFACE`, `LOSS_PCT`, `DURATION` | `0` (`3` without `NET_ADMIN`) |
| `idle` | Long-lived prober pod for `kubectl exec` | *(none)* | Runs indefinitely |
| `list` | Prints supported modes and env vars | *(none)* | `0` |

## Key Concepts

### Why Memory Is Killed (`137`) While CPU Is Throttled
CPU is a **compressible** resource: when a container hits its cgroup CPU quota (e.g., `--cpus=0.5`), the Linux CFS scheduler simply throttles its CPU time slices—the process slows down (`~50%` CPU in `docker stats`) but keeps running. Memory is **incompressible**: once a container hits its hard memory limit (`-m 64m --memory-swap 64m`), the kernel cannot reclaim more RAM and invokes the OOM killer, sending `SIGKILL` (`128 + 9 = 137`) with `OOMKilled=true`.

### Why `exec` Matters for PID 1
In `memory` mode (`exec tail /dev/zero`) and `cpu` mode (`exec stress-ng ...`), `exec` replaces the `bash` shell process with the target binary as PID 1. Without `exec`, `bash` stays PID 1 and the child process runs as PID 2; if the child is OOMKilled, the shell may survive or return a different exit code instead of the container immediately exiting with `137` (`OOMKilled=true`).

### Why `NET_ADMIN` Instead of `--privileged`
`--privileged` disables nearly all container isolation (granting full host device access and all Linux capabilities), which violates least-privilege security. `tc netem` only needs `CAP_NET_ADMIN` to modify network qdiscs inside the container's own network namespace, so granting `--cap-add NET_ADMIN` (alongside root in the container) is the minimal capability required.

## Observed Test Results (`pranav0708/fault-agent:1.0`)
- `list`: printed mode table, exited `0`.
- `FAULT=bogus`: printed usage to stderr, exited `2`.
- `FAULT=cpu` with `--cpus=0.5`: `docker stats` showed `50.68%` CPU (throttled to ~50%).
- `FAULT=memory` with `-m 64m --memory-swap 64m`: `OOMKilled=true ExitCode=137`.
- `FAULT=crash` with `CRASH_AFTER=2`: logged `crashing`, exited `1`.
- `FAULT=net-delay` with `--cap-add NET_ADMIN` and `DELAY_MS=300`: `tc qdisc show dev eth0` showed `qdisc netem 8001: root refcnt 11 limit 1000 delay 300ms`; `docker stop` triggered `trap` and logged `"event":"restored"`.
- `FAULT=net-loss` without `NET_ADMIN`: logged `run with NET_ADMIN capability`, exited `3`.
- `FAULT=load` (`DURATION=10`, `CONCURRENCY=5` against `shop-api`): `total=392 failures=0 requests_per_sec=39.20`.
- Multi-arch push: `docker buildx imagetools inspect` confirmed `linux/amd64` and `linux/arm64`.
