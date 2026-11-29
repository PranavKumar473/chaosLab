# Kubernetes Fault Injection Laboratory

A chaos-engineering laboratory that deliberately injects five classes of failure into a Kubernetes workload, proves automated self-healing via Ansible, and scores cluster resilience automatically.

![Kubernetes](https://img.shields.io/badge/Kubernetes-1.37-326CE5?logo=kubernetes&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-multi--arch-2496ED?logo=docker&logoColor=white)
![Ansible](https://img.shields.io/badge/Ansible-kubernetes.core-EE0000?logo=ansible&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12%20%2F%20Flask-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-22C55E)

> **Resilience Score: 100/100 (Grade A — Production-grade resilience)** — 7/7 recovery checks passed, 8,764 requests served under load with 0 failures. See the full [Resilience Scorecard (Markdown)](reports/scorecard.md) or [Resilience Scorecard (HTML)](reports/scorecard.html).

---

## Architecture

```mermaid
graph TB
    subgraph Control["Control Plane (Host / .venv)"]
        ANSIBLE["Ansible Control (site.yml + kubernetes.core)"]
        SCORECARD["Scorecard Generator (scorecard/generate.py)"]
        REPORTS["reports/ (JSON + HTML/MD Scorecard)"]
        ANSIBLE -->|"writes JSON reports"| REPORTS
        REPORTS --> SCORECARD
        SCORECARD -->|"generates"| REPORTS
    end

    subgraph Cluster["Minikube Cluster (Calico CNI + chaoslab Namespace)"]
        SVC["Service: shop-api (NodePort :5000)"]
        DEPLOY["Deployment: shop-api (3-6 replicas)"]
        PROBER["Pod: prober (fault-agent idle)"]
        HPA["HPA: shop-api (CPU 50%, 3-6)"]
        PDB["PDB: shop-api (minAvailable 2)"]
        METRICS["metrics-server (kube-system)"]
        FAULTS["Fault Resources (memory-hog, cpu-stress, cpu-load Job, NetworkPolicy, netdelay debug)"]

        PROBER -->|"steady-state HTTP probes"| SVC
        SVC --> DEPLOY
        DEPLOY -->|"CPU metrics"| METRICS
        METRICS --> HPA
        HPA -->|"scales replicas"| DEPLOY
        PDB -.->|"protects"| DEPLOY
        FAULTS -->|"injects faults / load"| DEPLOY
    end

    subgraph Images["Docker Hub Multi-Arch Images (amd64 + arm64)"]
        IMG_APP["pranav0708/shop-api:1.0"]
        IMG_AGENT["pranav0708/fault-agent:1.0"]
    end

    ANSIBLE -->|"steady-state, inject, observe, cleanup"| Cluster
    IMG_APP -.->|"runs"| DEPLOY
    IMG_AGENT -.->|"runs"| PROBER
    IMG_AGENT -.->|"runs"| FAULTS
```

---

## Fault Experiments & Measured Results

| Fault | How It Is Injected | Kubernetes Recovery Mechanism | Measured Result |
| :--- | :--- | :--- | :--- |
| **Pod failure** | Delete a running pod via Ansible (`kubernetes.core.k8s`) | ReplicaSet controller creates a replacement | Replaced, 3/3 ready in `33.5s` |
| **Container crash** | `POST /chaos/crash` (PID 1 calls `os._exit(1)`) | `kubelet` restarts container (`restartPolicy: Always`) | Restarted `0→1` in `0.7s` |
| **Liveness failure** | `POST /chaos/break-liveness` (`/healthz` returns `500`) | HTTP liveness probe (`3 × 5s`) triggers restart | Restarted `0→1` in `43.5s` |
| **CPU stress** | `stress-ng` (4 workers vs `500m` limit) + 20-worker HTTP load on `/work` | CFS CPU quota throttling + HPA (`autoscaling/v2`, 50% target) | Throttled to `501m` (`nr_throttled=726`, `0` restarts); HPA scaled `3→6` in `54.0s` (peak `235%` CPU), `6→3` in `117.9s`; `8,764` reqs, `0` failures |
| **Memory stress** | `tail /dev/zero` inside `128Mi` memory limit | cgroup OOM killer (`SIGKILL`, exit `137`) + kubelet restart backoff | OOMKilled (`exit 137`) in `6.1s`, `2` restarts; `shop-api` restarts unchanged (`1→1`), blast radius contained |
| **Network failure** | Deny-all ingress `NetworkPolicy` (20s) + ephemeral `kubectl debug` with `tc netem` (`+1500ms` for `10s`) | Calico CNI enforcement + HTTP readiness probe (`/ready`) | Blocked in `2.7s`, restored in `0.7s`; slow pod (`3.016s` RTT) removed from endpoints in `4.7s`, rejoined at `11.1s`, `0→0` restarts |

---

## Tech Stack

- **Docker**: Multi-stage builds (`python:3.12-slim`, `alpine:3.20`), multi-arch manifests (`linux/amd64` + `linux/arm64`) published to Docker Hub (`pranav0708/shop-api:1.0`, `pranav0708/fault-agent:1.0`).
- **Kubernetes**: Minikube (`v1.39.0`, Kubernetes `v1.37.0`) with Calico CNI (for `NetworkPolicy` enforcement) and `metrics-server` (for `kubectl top` and HPA).
- **Ansible**: `ansible-core 2.15.13` with `kubernetes.core` collection, reusable `steady_state` role, and `block`/`rescue`/`always` cleanup guarantees.
- **Python / Flask**: Lightweight target API (`shop-api`) running as PID 1 with health, readiness, CPU-work, Prometheus metrics, and gated chaos endpoints, unit-tested with `pytest`.
- **Jinja2**: Data-driven resilience scorecard generator producing offline HTML and GitHub-flavored Markdown reports.

---

## Repository Layout

```text
chaoslab/
├── app/            # Flask target app (shop-api), pytest suite, multi-stage Dockerfile
├── fault-agent/    # Custom Alpine fault-injection image (cpu, memory, load, crash, net-delay, net-loss, idle)
├── k8s/            # Base Kubernetes manifests (namespace, configmap, deployment, service, hpa, pdb, prober)
│   └── faults/     # Fault manifests & kubectl debug profile (applied dynamically by Ansible)
├── roles/          # Reusable Ansible steady_state verification role
├── experiments/    # Automated fault playbooks (pod_kill, crash, memory, cpu, network)
├── scorecard/      # Python scoring rubric, report generator, and HTML/Markdown Jinja2 templates
├── docs/           # Environment setup (SETUP.md) and phase-by-phase build notes (PHASE1.md..PHASE6.md)
├── reports/        # Generated resilience scorecards (scorecard.html, scorecard.md; raw *.json gitignored)
├── setup.yml       # Pre-flight cluster readiness check
├── site.yml        # Runs setup.yml + all 5 fault experiments sequentially
├── demo.sh         # One-command full lab run + scorecard regeneration
└── cleanup.sh      # Removes any leftover fault resources while keeping shop-api running
```

---

## Prerequisites

- **Docker Desktop** (running, logged in if pushing custom images)
- **Minikube** started with Calico CNI and `metrics-server` enabled:
  ```bash
  minikube start --driver=docker --cni=calico --cpus=4 --memory=6g
  minikube addons enable metrics-server
  ```
- **kubectl** pointing to the `minikube` context
- **Python 3** with a `.venv` containing `ansible`, `kubernetes`, `jinja2`, `jmespath`, and the `kubernetes.core` Ansible collection

See [docs/SETUP.md](docs/SETUP.md) for full host versions and step-by-step environment setup.

---

## Quick Start

1. **Images** — Pull the published multi-arch images (`pranav0708/shop-api:1.0` and `pranav0708/fault-agent:1.0`) automatically via Kubernetes, or build and push your own from `app/` and `fault-agent/`.
2. **Deploy the base workload** (applies only `k8s/*.yaml`; manifests in `k8s/faults/` are applied and cleaned up automatically by Ansible, not directly):
   ```bash
   kubectl apply -f k8s/
   ```
3. **Run all five experiments and generate the scorecard**:
   ```bash
   ./demo.sh
   ```
4. **View the scorecard**:
   - Open `reports/scorecard.html` locally in a browser, or read [reports/scorecard.md](reports/scorecard.md).
5. **Tear down fault resources** (if an experiment was interrupted manually):
   ```bash
   ./cleanup.sh
   ```

---

## How It Works

Every Ansible experiment follows a deterministic five-stage chaos-engineering cycle. First, the reusable `steady_state` role verifies that at least three `shop-api` pods are `Ready` and that the in-cluster `prober` pod receives a valid `200` JSON response from the Service. Next, the playbook injects a targeted fault (deleting a pod, invoking a `/chaos/*` endpoint, applying a resource-stress workload, applying a deny-all `NetworkPolicy`, or launching an ephemeral `kubectl debug` container with `tc netem`). It then polls the Kubernetes API to observe the platform's recovery mechanism, re-runs `steady_state` to prove recovery, and writes structured timings and metrics to `reports/<experiment>.json` while an `always:` block guarantees cleanup. Finally, `scorecard/generate.py` evaluates all available JSON reports against a 7-check, 100-point rubric to produce the HTML and Markdown scorecards.

---

## Results

- **Score:** `100/100 (100%)` — **Grade A (Production-grade resilience)**
- **KPIs:** `7/7` checks passed · Fastest recovery: `0.7s` (Network restore) · Slowest recovery: `54.0s` (HPA scale-out) · Requests served under load: `8,764` (`0` failures, `73.0 req/s`)
- Every result is generated directly from live cluster runs and is fully reproducible via `./demo.sh`.
- View reports: [reports/scorecard.md](reports/scorecard.md) · [reports/scorecard.html](reports/scorecard.html)

---

## Learning & Phase Map

This repository is tagged commit-by-commit from `phase-0` through `phase-7`, with accompanying notes in `docs/` so every layer can be inspected independently (`git checkout phase-N`):

| Tag | What It Adds | Documentation |
| :--- | :--- | :--- |
| `phase-0` | Local toolchain, Python `.venv`, Minikube with Calico + `metrics-server` | [docs/SETUP.md](docs/SETUP.md) |
| `phase-1` | Flask `shop-api` target app, `pytest` unit tests, multi-arch image (`1.0`) | [docs/PHASE1.md](docs/PHASE1.md) |
| `phase-2` | Custom Alpine `fault-agent` image (`cpu`, `memory`, `load`, `crash`, `net-delay`, `net-loss`, `idle`) | [docs/PHASE2.md](docs/PHASE2.md) |
| `phase-3` | Kubernetes base manifests (`Deployment`, `Service`, `HPA`, `PDB`, `prober`) and fault manifests | [docs/PHASE3.md](docs/PHASE3.md) |
| `phase-4` | Ansible framework (`steady_state` role, `setup.yml`) + `pod_kill` and `crash` experiments | [docs/PHASE4.md](docs/PHASE4.md) |
| `phase-5` | `memory`, `cpu` (throttling + HPA), and `network` (Calico + `tc netem`) experiments + `site.yml` | [docs/PHASE5.md](docs/PHASE5.md) |
| `phase-6` | Resilience scorecard generator (HTML + Markdown), `demo.sh`, and `cleanup.sh` | [docs/PHASE6.md](docs/PHASE6.md) |
| `phase-7` | Project README, architecture diagram, MIT license, and repository polish | [README.md](README.md) |

---

## Mapping to Lab Program (Project 30)

This project implements **Project 30: Kubernetes Fault Injection Laboratory**:

- **Five Fault Classes**: Pod failure (`experiments/pod_kill.yml`), container crash & hung process (`experiments/crash.yml`), CPU stress (`experiments/cpu.yml`), memory stress (`experiments/memory.yml`), and network failure (`experiments/network.yml`) — summarized in the [Fault Experiments table](#fault-experiments--measured-results).
- **Docker**: Multi-stage target app (`app/Dockerfile`) and reusable fault-injection image (`fault-agent/Dockerfile`), tagged with explicit versions and published multi-arch.
- **Kubernetes**: Self-healing primitives (`Deployment`/ReplicaSet, liveness & readiness probes, resource limits, `HPA`, `PDB`, and Calico `NetworkPolicy`) isolated in the `chaoslab` namespace.
- **Ansible**: Automated steady-state checks, fault injection, recovery observation, JSON reporting, and guaranteed cleanup via `kubernetes.core`.
- **Quantified Resilience Outcome**: Automated 100-point resilience scorecard (`scorecard/scoring.py`, `scorecard/generate.py`) backed by live experiment telemetry.

---

## Roadmap / Future Work

The following items are **not yet built** and represent logical production-hardening next steps:

- **Prometheus + Grafana** for live time-series observability instead of static post-run scorecards.
- **GitHub Actions CI** running the full fault-injection suite automatically against an ephemeral `kind` cluster.
- **Helm chart** packaging the `shop-api` deployment, HPA, PDB, and configurable probe/limit values.
- **Multi-node Kubernetes cluster** to test real node failures and validate `PodDisruptionBudget` enforcement under node drain/eviction.
- **Lightweight web UI** to trigger individual experiments and stream live pod status.
- **Cloud deployment (EKS / GKE)** to benchmark recovery timings on managed control planes.

---

## Author & License

Built by **Pranav Kumar** ([GitHub](https://github.com/PranavKumar473)). Released under the [MIT License](LICENSE).
