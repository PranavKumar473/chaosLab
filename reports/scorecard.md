# Resilience Scorecard

_Generated: 2026-11-29 14:19:54 UTC_

**Score: 100/100 (100%) — Grade A (Production-grade resilience)**

## Key Metrics

- **Checks Passed:** 7/7 (0 not run)
- **Fastest Recovery:** `0.7s` (Network restore)
- **Slowest Recovery:** `54.0s` (HPA scale-out)
- **Requests Served Under Load:** `8,764` (0 failures, 73.0 req/s)

## Experiment Results

| Check | Category | Status | Weight | Metric |
| :--- | :--- | :--- | :---: | :--- |
| Pod kill & ReplicaSet replacement | Pod Failure | **PASS** | 15/15 | `33.5s recovery` |
| PID 1 crash & kubelet restart | Container Crash | **PASS** | 15/15 | `0→1 restarts` |
| Hung app liveness probe restart | Container Crash | **PASS** | 15/15 | `43.5s liveness recovery` |
| OOMKill containment (exit 137) | Memory Stress | **PASS** | 15/15 | `exit 137, 2 restarts` |
| Noisy-neighbour CFS throttling | CPU Stress | **PASS** | 10/10 | `501m / 500m limit, nr_throttled=726` |
| HPA scale-out & scale-in under load | CPU Stress | **PASS** | 15/15 | `3→6, 0 failures` |
| NetworkPolicy partition & latency isolation | Network Failure | **PASS** | 15/15 | `blocked+restored; latency pod stayed up` |


## Fault → Mechanism Reference

| Fault | Kubernetes Mechanism | What It Demonstrates |
| :--- | :--- | :--- |
| Pod failure | `ReplicaSet controller` | Detects missing pod and reconciles back to 3 ready replicas automatically |
| Container crash (PID 1 exit) | `kubelet restartPolicy: Always` | Immediately restarts exited container in place without deleting the pod |
| Hung application | `HTTP liveness probe (/healthz)` | Kills and restarts unresponsive containers after 3 consecutive probe failures |
| Memory exhaustion | `cgroup memory limit + OOM killer (137)` | Kills only the offending pod with CrashLoopBackOff; blast radius contained |
| CPU saturation & load spike | `CFS CPU quota throttle + HPA (autoscaling/v2)` | Throttles noisy neighbours without killing them; scales replicas out and back in |
| Network partition & latency | `Calico NetworkPolicy + readiness probe (/ready)` | Enforces ingress isolation; removes slow pods from endpoints without unnecessary restarts |


---

*Generated from live experiment data · 5 experiments · chaoslab*
