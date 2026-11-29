# Phase 6: Resilience Scorecard

## Purpose
The Resilience Scorecard translates the raw JSON evidence produced by all five ChaosLab fault experiments (`pod_kill`, `crash`, `memory`, `cpu`, `network`) into a single quantified resilience score, letter grade, and SRE metrics summary. It produces both a self-contained dark-mode HTML dashboard (`reports/scorecard.html`) and a GitHub-ready Markdown report (`reports/scorecard.md`).

## Scoring Rubric (100 Points Total)

| Check ID | Category | Description | Weight | Pass Criteria |
| :--- | :--- | :--- | :---: | :--- |
| `pod_failure` | Pod Failure | Pod kill & ReplicaSet replacement | 15 | `pod_kill.json` passed and killed pod is absent from `new_pods` |
| `container_crash` | Container Crash | PID 1 crash & kubelet restart | 15 | `crash.json` passed and `crash_test.restarts_after > restarts_before` |
| `liveness_recovery` | Container Crash | Hung app liveness probe restart | 15 | `liveness_test.restarts_after > restarts_before` |
| `memory_oom` | Memory Stress | OOMKill containment (exit 137) | 15 | `memory.json` passed, `exit_code == 137`, and `shop-api` restarts unchanged |
| `cpu_throttle` | CPU Stress | Noisy-neighbour CFS throttling | 10 | Observed CPU `<= 600m` (500m limit) and `restart_count == 0` |
| `cpu_autoscale` | CPU Stress | HPA scale-out & scale-in under load | 15 | `peak_replicas > baseline_replicas`, `failures == 0`, scaled back to baseline |
| `network_resilience` | Network Failure | NetworkPolicy partition & latency isolation | 15 | Partition restored (`time_to_restore_s > 0`) and latency pod restarts unchanged |

### Grade Bands
| Score (% of attempted) | Grade | Meaning |
| :--- | :---: | :--- |
| 90–100% | **A** | Production-grade resilience |
| 75–89% | **B** | Resilient with minor gaps |
| 60–74% | **C** | Partially resilient |
| < 60% | **D** | Needs hardening |

Missing experiment reports are marked **NOT RUN** and excluded from the attempted denominator without crashing.

## How to Regenerate
```bash
source .venv/bin/activate
python scorecard/generate.py
```
`generate.py` is pure and read-only with respect to the cluster: it reads whatever JSON reports exist in `reports/` and re-runs no Kubernetes or Ansible actions.

To run the entire lab end-to-end and regenerate the scorecard (e.g., for a live demo):
```bash
./demo.sh
```
To strip any leftover fault resources while leaving `shop-api` and `prober` running:
```bash
./cleanup.sh
```

## Achieved Score
- **Score:** `100/100 (100%)` — **Grade A (Production-grade resilience)** — `7/7` checks passed
- **Fastest Recovery:** `0.7s` (Network restore)
- **Slowest Recovery:** `54.0s` (HPA scale-out)
- **Requests Served Under Load:** `8,764` (`0` failures, `73.0 req/s`)
