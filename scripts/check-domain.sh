#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

selection=""
run_nfr=false
for group in "$@"; do
    case "$group" in
        unit|component|functional) ;;
        nfr) run_nfr=true ;;
        *)
            printf 'Usage: %s [unit|component|functional|nfr] ...\n' "$0" >&2
            exit 2
            ;;
    esac
    selection="${selection:+$selection or }$group"
done

if [[ -z "$selection" ]]; then
    python -m pytest
    run_nfr=true
else
    status=0
    python -m pytest -m "$selection" || status=$?
    if [[ "$selection" == functional && "$status" -eq 5 ]]; then
        printf 'No functional tests collected.\n'
    elif [[ "$status" -ne 0 ]]; then
        exit "$status"
    fi
fi

if "$run_nfr"; then
    python scripts/check_test_portfolio.py
    python scripts/check_lint.py
    lint-imports --no-cache
    python scripts/check_mutations.py
fi
