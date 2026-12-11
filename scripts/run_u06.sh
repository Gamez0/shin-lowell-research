#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
python -m scripts.audit_u06
python -m scripts.register_u06_sample
python -m scripts.verify_u06_cases
python -m scripts.reconcile_u06_filings
python -m scripts.replay_u06_aapl
python -m scripts.research_u06_candidates
python -m scripts.audit_u06 --require-score-ready
