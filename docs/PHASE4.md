# Phase 4: Ansible Framework & Pod-Kill / Crash Experiments

## What Was Built
- **`ansible.cfg`**: Points to `inventory.ini`, `roles_path = roles`, `stdout_callback = yaml`.
- **`inventory.ini`**: Localhost connection using `{{ansible_playbook_python}}` (the `.venv` Python interpreter).
- **`group_vars/all.yml`**: Shared variables (`namespace: chaoslab`, `service_url`, `expected_replicas: 3`, `k8s_context: minikube`, `reports_dir: "{{ inventory_dir }}/reports"`).
- **`setup.yml`**: Pre-flight playbook verifying `reports/` exists, `chaoslab` namespace exists, 3 `shop-api` pods are Running, and `prober` can curl the Service.
- **`roles/steady_state/tasks/main.yml`**: Reusable role asserting `>= 3` Ready `shop-api` pods and a healthy `200` JSON response from `prober`.
- **`experiments/pod_kill.yml`**: Deletes a running `shop-api` pod and verifies the ReplicaSet replaces it and restores steady state.
- **`experiments/crash.yml`**: Tests both immediate process crash (`POST /chaos/crash`) and hung app recovery (`POST /chaos/break-liveness` -> liveness probe restart).

## Experiment Lifecycle
Every experiment follows the same 5-stage pattern:
1. **Steady-State Check** (`steady_state` role): Confirm `>= 3` Ready pods and healthy HTTP response.
2. **Inject**: Delete a pod (`pod_kill.yml`), or trigger `/chaos/crash` and `/chaos/break-liveness` (`crash.yml`).
3. **Observe**: Poll Kubernetes API until replicas are ready / pod finishes terminating / `restartCount` increments.
4. **Verify Recovery** (`steady_state` role): Re-confirm `>= 3` Ready pods and healthy HTTP response.
5. **Report JSON**: Write structured results and timestamps to `reports/<experiment>.json`.

## Summary of Results
- **`setup.yml`**: Passed (`ok=8`, `failed=0`) — 3 `shop-api` pods running, `prober` reachable.
- **`experiments/pod_kill.yml`**: Passed (`ok=24`, `failed=0`) — Killed `shop-api-679c8476fc-bj2gj`, ReplicaSet replaced it (~33s including graceful termination), 3 replicas ready. Report: `reports/pod_kill.json`.
- **`experiments/crash.yml`**: Passed (`ok=28`, `failed=0`) —
  - Crash test: `shop-api-679c8476fc-gk6hh` restarted `0 -> 1` (~0.7s).
  - Liveness test: `shop-api-679c8476fc-nkccl` restarted `0 -> 1` (~43s after 3 failed `/healthz` probes).
  - Report: `reports/crash.json`.
