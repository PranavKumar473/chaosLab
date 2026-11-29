# Phase 3: Kubernetes Manifests & Recovery Mechanisms

## Deployed Resources (`chaoslab` Namespace)
- **`k8s/namespace.yaml`**: Isolates all ChaosLab workloads in the `chaoslab` namespace with `app.kubernetes.io/part-of: chaoslab`.
- **`k8s/configmap.yaml`**: Supplies `APP_VERSION="1.0"`, `PORT="5000"`, and `CHAOS_ENABLED="true"` to `shop-api` via `envFrom`.
- **`k8s/deployment.yaml`**: Runs 3 `shop-api` replicas (`pranav0708/shop-api:1.0`) with non-root `securityContext`, resource requests (`100m` CPU / `64Mi` RAM) and limits (`250m` CPU / `128Mi` RAM), `RollingUpdate` (`maxUnavailable: 0`, `maxSurge: 1`), and liveness/readiness probes.
- **`k8s/service.yaml`**: Exposes `shop-api` internally at `shop-api.chaoslab.svc.cluster.local:5000` (`NodePort`).
- **`k8s/hpa.yaml`**: `HorizontalPodAutoscaler` (`autoscaling/v2`) targeting `shop-api` (`minReplicas: 3`, `maxReplicas: 6`, target `50%` CPU utilization, `30s` scale-down stabilization window).
- **`k8s/pdb.yaml`**: `PodDisruptionBudget` enforcing `minAvailable: 2` (`ALLOWED DISRUPTIONS = 1` at 3 replicas).
- **`k8s/prober.yaml`**: Idle `fault-agent` pod (`FAULT=idle`) used for in-cluster `curl` checks.
- **`k8s/faults/`** (manifested now, executed in Phase 5 by Ansible):
  - `memory-hog.yaml`: Deployment allocating memory until OOMKilled (`128Mi` limit).
  - `cpu-load-job.yaml`: Batch Job sending concurrent `/work` load (`CONCURRENCY=20`, `DURATION=120s`).
  - `cpu-stress.yaml`: Noisy-neighbor CPU stress pod (`500m` CPU limit).
  - `netpol-deny.yaml`: `NetworkPolicy` blocking all ingress to `app: shop-api`.

## Recovery Mechanisms Explained
- **Liveness Probe (`/healthz`)**: Detects hung/dead containers (`500` after `failureThreshold: 3`) and triggers kubelet to restart the container.
- **Readiness Probe (`/ready`)**: Removes unready pods (`503` after `failureThreshold: 1`) from Service endpoints so traffic is routed only to healthy pods.
- **ReplicaSet (via Deployment)**: Automatically recreates deleted or terminated pods to maintain `replicas: 3`.
- **HorizontalPodAutoscaler (HPA)**: Reads CPU metrics from `metrics-server` and scales `shop-api` between 3 and 6 replicas when average CPU utilization exceeds `50%`.
- **PodDisruptionBudget (PDB)**: Guarantees at least 2 `shop-api` pods remain available during voluntary disruptions (e.g., node drains).
- **NetworkPolicy (enforced by Calico CNI)**: Controls pod-level ingress/egress traffic; `deny-shop-ingress` isolates `shop-api` until removed.

## Verification Summary
- **Pods**: 3 `shop-api` pods (`1/1 Running`) + `prober` (`1/1 Running`).
- **Endpoints**: 3 `shop-api` pod IPs on port `5000`.
- **In-cluster curl (`prober` -> `shop-api`)**: Returned `200` JSON with `service`, `pod`, `version`, `uptime_seconds`.
- **HPA**: Reported `cpu: 2%/50%` (`MINPODS=3`, `MAXPODS=6`, `REPLICAS=3`).
- **PDB**: Reported `MIN AVAILABLE=2`, `ALLOWED DISRUPTIONS=1`.
- **Calico NetworkPolicy test**: Applying `netpol-deny.yaml` caused `prober` curl to time out (`EXIT:28`); deleting it restored `200` responses immediately.
