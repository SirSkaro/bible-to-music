# ADR 0005 · Pin direct Python dependencies

**Decision.** Pin the direct development tools, optional desktop dependency and setuptools build backend in [`pyproject.toml`](../../pyproject.toml). Let pip resolve indirect dependencies and select compatible distributions for the target Python version, operating system and architecture. Document any additional constraint that addresses a known incompatibility.

**Reason.** Direct pins keep the versions of tools such as Ruff, Import Linter, pytest and Cosmic Ray consistent across development environments. Resolving indirect dependencies at install time lets pip follow upstream platform markers and select the appropriate wheels. Fresh installations may resolve different indirect versions across platforms or over time.

**Build setup.** Use CPython 3.13 for development and install the project with the `dev` and `desktop` extras. The full gate exercises Qt. Pip installs the pinned setuptools backend in an isolated build environment. To install without network access, use pip's `--no-index --find-links` options with a local directory containing the compatible distributions and their build dependencies. [Setup commands](../../README.md#offline-verification)

**WavPack setup.** Pin the native command-line pair by release version and source archive SHA-256 in the installer. Build the same checked archive with the host C toolchain on each supported architecture. Link `libwavpack` statically into both programs and install them next to the virtual environment's Python executable. Update the version and digest together and verify lossless restoration with the offline gate. [Installer](../../scripts/install-wavpack.sh) · [Setup commands](../../README.md#wavpack-setup) · [ADR 0017](0017-lossless-wavpack-storage.md)

**Update procedure.**

1. Update the direct pins in `pyproject.toml` as needed.
2. Install in a fresh CPython 3.13 environment, run `python -m pip check`, and run the full offline gate on the affected supported platforms. Verify installation and the gate before adding a platform to the support policy.
