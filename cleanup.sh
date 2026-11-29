#!/usr/bin/env bash
set -euo pipefail
# Removes all fault resources but leaves the base app running.
NS=chaoslab
CTX=minikube
kubectl --context "$CTX" -n "$NS" delete deployment memory-hog --ignore-not-found
kubectl --context "$CTX" -n "$NS" delete pod cpu-stress --ignore-not-found
kubectl --context "$CTX" -n "$NS" delete job cpu-load --ignore-not-found
kubectl --context "$CTX" -n "$NS" delete networkpolicy deny-shop-ingress --ignore-not-found
echo "Fault resources removed. Base app (shop-api + prober) still running."
