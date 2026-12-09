#!/usr/bin/env bash
set -euo pipefail

venv="${VIRTUAL_ENV:?Activate the Python virtual environment first.}"
version=5.9.0
archive_name="wavpack-$version.tar.xz"
digest=b5291bc4e6d69ebbd3da3800c5bf4a70f19bb92679b23e09b3b612c1e648d1ff
build_dir=$(mktemp -d)
trap 'rm -rf "$build_dir"' EXIT

archive="${1:-$build_dir/$archive_name}"
if [[ $# -eq 0 ]]; then
    curl --fail --location --silent --show-error --max-time 120 \
        "https://www.wavpack.com/$archive_name" --output "$archive"
fi

"$venv/bin/python" - "$archive" "$digest" <<'PY'
import hashlib
import sys

archive, expected = sys.argv[1:]
with open(archive, "rb") as source:
    if hashlib.file_digest(source, "sha256").hexdigest() != expected:
        raise SystemExit(f"Unexpected WavPack source checksum: {archive}")
PY

tar -xf "$archive" -C "$build_dir"
cd "$build_dir/wavpack-$version"
./configure --disable-shared --enable-static --disable-asm
make cli/wavpack cli/wvunpack
install -m 755 cli/wavpack cli/wvunpack "$venv/bin/"
