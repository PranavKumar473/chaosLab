#!/usr/bin/env bash
set -euo pipefail

FAULT="${FAULT:-${1:-}}"
DURATION="${DURATION:-60}"

log() {
  local event="$1"
  local detail="${2:-}"
  local ts
  ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  detail="${detail//\"/\\\"}"
  printf '{"time":"%s","component":"fault-agent","fault":"%s","event":"%s","detail":"%s"}\n' \
    "$ts" "${FAULT:-none}" "$event" "$detail"
}

print_usage() {
  cat << 'USAGE'
ChaosLab fault-agent modes:
  MODE       ENV VARS                                          DESCRIPTION
  cpu        DURATION (60), CPU_WORKERS (2), CPU_LOAD (100)    CPU stress via stress-ng
  memory     (none)                                            Allocate memory until OOMKilled (exit 137)
  load       TARGET_URL, DURATION (60), CONCURRENCY (20)       Concurrent HTTP load generator
  crash      CRASH_AFTER (10)                                  Sleep then exit 1
  net-delay  IFACE (eth0), DELAY_MS (1500), DURATION (60)      Add netem packet delay (requires NET_ADMIN)
  net-loss   IFACE (eth0), LOSS_PCT (50), DURATION (60)        Add netem packet loss (requires NET_ADMIN)
  idle       (none)                                            Stay alive for kubectl exec probing
  list       (none)                                            Print this mode table and exit 0
USAGE
}

if [[ -z "$FAULT" ]]; then
  print_usage >&2
  exit 2
fi

case "$FAULT" in
  list)
    print_usage
    exit 0
    ;;

  cpu)
    CPU_WORKERS="${CPU_WORKERS:-2}"
    CPU_LOAD="${CPU_LOAD:-100}"
    log "start" "stress-ng cpu=${CPU_WORKERS} load=${CPU_LOAD}% duration=${DURATION}s"
    exec stress-ng --cpu "$CPU_WORKERS" --cpu-load "$CPU_LOAD" --timeout "${DURATION}s" --metrics-brief
    ;;

  memory)
    log "start" "allocating until OOM"
    # exec replaces bash as PID 1 so OOM killer targets the allocating process directly (exit 137)
    exec tail /dev/zero
    ;;

  load)
    TARGET_URL="${TARGET_URL:-http://shop-api.chaoslab.svc.cluster.local:5000/work}"
    CONCURRENCY="${CONCURRENCY:-20}"
    TMPDIR_LOAD="$(mktemp -d)"
    trap 'rm -rf "$TMPDIR_LOAD"' EXIT

    log "start" "target=${TARGET_URL} concurrency=${CONCURRENCY} duration=${DURATION}s"
    end_ts=$(( $(date +%s) + DURATION ))

    for i in $(seq 1 "$CONCURRENCY"); do
      (
        req=0
        fail=0
        while [[ $(date +%s) -lt $end_ts ]]; do
          if curl -s -o /dev/null --max-time 2 "$TARGET_URL"; then
            req=$((req + 1))
          else
            req=$((req + 1))
            fail=$((fail + 1))
          fi
        done
        echo "$req $fail" > "${TMPDIR_LOAD}/worker_${i}.txt"
      ) &
    done
    wait

    total=0
    failures=0
    for f in "${TMPDIR_LOAD}"/worker_*.txt; do
      read -r w_req w_fail < "$f"
      total=$((total + w_req))
      failures=$((failures + w_fail))
    done

    rps=$(awk -v t="$total" -v d="$DURATION" 'BEGIN { if (d > 0) printf "%.2f", t / d; else print "0.00" }')
    log "summary" "total=${total} failures=${failures} requests_per_sec=${rps}"
    exit 0
    ;;

  crash)
    CRASH_AFTER="${CRASH_AFTER:-10}"
    log "start" "sleeping ${CRASH_AFTER}s before crashing"
    sleep "$CRASH_AFTER"
    log "crashing" "exiting with code 1"
    exit 1
    ;;

  net-delay|net-loss)
    IFACE="${IFACE:-eth0}"
    if [[ "$FAULT" == "net-delay" ]]; then
      DELAY_MS="${DELAY_MS:-1500}"
      NETEM_ARGS="delay ${DELAY_MS}ms"
    else
      LOSS_PCT="${LOSS_PCT:-50}"
      NETEM_ARGS="loss ${LOSS_PCT}%"
    fi

    if ! tc qdisc add dev "$IFACE" root netem $NETEM_ARGS 2>/tmp/tc_err; then
      err_msg="$(tr '\n' ' ' < /tmp/tc_err || true)"
      log "error" "tc failed (${err_msg}): run with NET_ADMIN capability"
      exit 3
    fi

    CLEANED=0
    cleanup_qdisc() {
      if [[ "$CLEANED" -eq 0 ]]; then
        CLEANED=1
        tc qdisc del dev "$IFACE" root 2>/dev/null || true
        log "restored" "removed netem qdisc on ${IFACE}"
      fi
    }
    trap 'cleanup_qdisc; exit 0' TERM INT

    log "start" "applied netem (${NETEM_ARGS}) on ${IFACE} for ${DURATION}s"
    sleep "$DURATION" &
    wait "$!" || true
    cleanup_qdisc
    exit 0
    ;;

  idle)
    log "prober ready" "sleeping indefinitely"
    exec sleep infinity
    ;;

  *)
    print_usage >&2
    exit 2
    ;;
esac
