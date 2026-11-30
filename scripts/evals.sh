#!/usr/bin/env bash
# The eval suite (docs/evals.md): E1, E4-E6 locally, then E2-E4 in Athena with the production SQL.
# scripts/deploy.sh runs this first and stops on any failure.
# Usage: ./scripts/evals.sh   (with requirements-dev.txt installed and AWS credentials for the stack)
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== E1, E4, E5, E6 and suite coverage (local)"
python3 -m pytest -q
echo "== E2, E3, E4 (Athena, eval database)"
python3 evals/gold.py
