#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

verbose=false
if [[ ${1:-} == --verbose ]]; then
    verbose=true
    shift
fi

for option in "$@"; do
    if [[ $option == --help || $option == -h ]]; then
        python -m scripts._verification "$@"
        printf '\nPut --verbose first to stream the full console output.\n'
        exit 0
    fi
done

if [[ $verbose == true ]]; then
    exec python -m scripts._verification "$@"
fi

log_path=$(mktemp "${TMPDIR:-/tmp}/bible-music-verify.XXXXXXXX")
if python -m scripts._verification "$@" >"$log_path" 2>&1; then
    printf 'Verification passed. Log: %s\n' "$log_path"
else
    status=$?
    printf 'Verification failed (exit %s). Log: %s\n' "$status" "$log_path" >&2
    exit "$status"
fi
