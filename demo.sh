#!/usr/bin/env bash
set -euo pipefail
# Runs the full lab end to end and regenerates the scorecard.
echo "== Kubernetes Fault Injection Laboratory — full demo =="
source .venv/bin/activate
ansible-playbook site.yml
python scorecard/generate.py
deactivate
echo "== Done. Open reports/scorecard.html =="
