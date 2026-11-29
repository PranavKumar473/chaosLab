# Phase 5: Memory, CPU, and Network Fault Experiments

## Experiments Implemented
1. **Memory Stress (`experiments/memory.yml`)**
   - **Goal:** Prove Kubernetes memory limits kill only the offending container (`OOMKilled`, exit `137`), kubelet restarts it with backoff, and `shop-api` is completely unaffected.
   - **Injected:** `k8s/faults/memory-hog.yaml` (`FAULT=memory`, `128Mi` memory limit).
   - **Recovery Mechanism:** Linux cgroup memory limit → kernel OOM killer (`SIGKILL`, exit `137`) → kubelet restart with `CrashLoopBackOff` backoff; blast radius contained to `memory-hog`.
   - **Observed Results (`reports/memory.json`):**
     - `memory-hog-5659d89f7d-w625s` OOMKilled (`exit_code: 137`) in **`6.1s`**.
     - Restarted **`2`** times.
     - `shop-api` restarts unchanged (**`1 → 1`**), `app_affected: false`, steady state maintained throughout.

2. **CPU Stress & Autoscaling (`experiments/cpu.yml`)**
   - **Goal:** Prove CPU limits throttle noisy neighbours without killing them (Part A) and HPA automatically scales `shop-api` out under HTTP CPU load and scales back in after load stops (Part B).
   - **Injected:**
     - Part A: `k8s/faults/cpu-stress.yaml` (`4` workers at `100%` requesting ~`4000m`, capped at `500m` CPU limit).
     - Part B: `k8s/faults/cpu-load-job.yaml` (`CONCURRENCY=20`, `DURATION=120s` hitting `/work`).
   - **Recovery Mechanism:**
     - Part A: Linux CFS cgroup CPU quota throttled `cpu-stress` to its `500m` limit without restarting it.
     - Part B: `metrics-server` → `HorizontalPodAutoscaler` (`target: 50%` of `100m` CPU request) → Deployment scale-out (`3 → 6`), then scale-in (`6 → 3`) after the `30s` stabilization window.
   - **Observed Results (`reports/cpu.json`):**
     - Noisy neighbour: observed **`501m`** (limit `500m`), `nr_throttled = 726`, `throttled_usec = 27617170`, `restart_count = 0`, `shop-api` healthy.
     - Autoscaling: scaled **`3 → 6`** replicas in **`54.0s`** (peak CPU **`235%`**), scaled back to **`3`** in **`117.9s`** after load stopped.
     - Load summary: `total=8764 failures=0 requests_per_sec=73.03`.

3. **Network Partition & Latency (`experiments/network.yml`)**
   - **Goal:** Prove Calico enforces ingress `NetworkPolicy` isolation and recovers cleanly on policy removal (Part A), and prove readiness probes isolate a high-latency pod from Service endpoints without triggering an unnecessary liveness restart (Part B).
   - **Injected:**
     - Part A: `k8s/faults/netpol-deny.yaml` (deny-all ingress `NetworkPolicy` held for `20s`).
     - Part B: Ephemeral `kubectl debug` container (`k8s/faults/netdelay-debug.json`) applying `tc netem delay 1500ms` for `10s` on `eth0`.
   - **Recovery Mechanism:**
     - Part A: Calico CNI enforces deny-all ingress; removing the policy restores connectivity with zero pod restarts.
     - Part B: Readiness probe (`timeout: 1s`, `period: 3s`, `failureThreshold: 1`) detects the slow pod and removes it from Service `Endpoints` while healthy replicas keep serving traffic; once the `10s` delay clears, the pod auto-rejoins `Endpoints` without triggering the liveness probe (`3 × 5s = 15s`).
   - **Observed Results (`reports/network.json`):**
     - Partition: blocked within **`2.7s`**, held **`20s`**, restored in **`0.7s`** after policy deletion.
     - Latency: `+1500ms` on `shop-api-679c8476fc-kp5qv` (observed **`3.016s`** round-trip), removed from endpoints in **`4.7s`**, rejoined at **`11.1s`**, restarts **`0 → 0`**, debug logs confirmed `"restored"`.

## Fault → Mechanism → Result

| Fault | K8s Recovery Mechanism | Result |
| :--- | :--- | :--- |
| Memory exhaustion (`128Mi` limit) | cgroup OOM killer (`137`) + kubelet restart backoff | **PASSED** — OOMKilled in `6.1s`, `2` restarts; `shop-api` untouched (`1 → 1`) |
| Noisy-neighbour CPU (`4000m` demand, `500m` limit) | cgroup CFS CPU quota throttling | **PASSED** — capped at `501m` (`nr_throttled=726`), `0` restarts, `shop-api` healthy |
| HTTP CPU load (`20` concurrent workers, `120s`) | `metrics-server` + HPA (`50%` target, `3–6` replicas) | **PASSED** — `3 → 6` in `54.0s` (`235%` peak CPU), `6 → 3` in `117.9s`, `8764` reqs / `0` failures |
| Ingress network partition (`deny-shop-ingress`) | Calico `NetworkPolicy` enforcement & immediate reconcile on delete | **PASSED** — blocked in `2.7s`, held `20s`, restored in `0.7s` |
| Pod network latency (`+1500ms` for `10s`) | Readiness probe endpoint removal vs. liveness threshold | **PASSED** — `3.016s` observed, removed in `4.7s`, rejoined at `11.1s`, `0 → 0` restarts |

## Why CPU Is Throttled While Memory Is Killed
CPU is a **compressible** resource: when a container tries to use more than its cgroup CPU limit (`500m`), the Linux CFS scheduler simply pauses its runnable threads until the next quota period (`nr_throttled=726`), slowing it down without terminating it (`restarts=0`). Memory is **incompressible**: once a container exhausts its cgroup memory limit (`128Mi`), the kernel cannot reclaim anonymous pages and invokes the OOM killer (`SIGKILL`, exit code `137`), killing only the offending container while keeping other pods on the node safe.

## Orchestration & Cleanup
- Added `site.yml` to run `setup.yml` and all 5 experiments (`pod_kill`, `crash`, `memory`, `cpu`, `network`) end-to-end.
- Every experiment uses `block` / `rescue` / `always` so fault resources (`memory-hog`, `cpu-stress`, `cpu-load`, `deny-shop-ingress`, and ephemeral-debugged pod) are always cleaned up even on failure.
