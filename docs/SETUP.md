# ChaosLab Environment Setup

## Host Environment
- **OS:** macOS 26.6.2 (Build 25G83, Darwin Kernel 25.6.0, Apple Silicon `arm64`, 10 CPUs, 16 GB RAM)
- **Docker Hub Account:** `pranav0708`
- **GitHub Repository:** `PranavKumar473/chaoslab`

## Tool Versions
| Tool | Version |
| :--- | :--- |
| Docker | `29.9.2` (build `a82e528`) |
| Minikube | `v1.39.0` (Kubernetes `v1.37.0`, containerd `2.3.4`) |
| kubectl | `v1.37.2` (Kustomize `v5.8.1`) |
| Python | `3.9.6` |
| Git | `2.54.0` |
| Ansible (`.venv`) | `8.7.0` (`ansible-core 2.15.13`) |
| `kubernetes` Python SDK (`.venv`) | `35.0.0` |
| `jinja2` (`.venv`) | `3.1.6` |
| Ansible Collection | `kubernetes.core` |

## Cluster Startup
```bash
minikube start --driver=docker --cni=calico --cpus=4 --memory=6g
minikube addons enable metrics-server
minikube addons enable dashboard
```

### Why Calico and metrics-server Are Required
- **Calico CNI:** Enforces Kubernetes `NetworkPolicy` resources (which Minikube's default `kindnet` CNI ignores), enabling the network partition/failure experiment.
- **metrics-server:** Exposes live node and pod CPU/memory utilization metrics required by `kubectl top` and the `HorizontalPodAutoscaler` (HPA) during CPU stress experiments.
