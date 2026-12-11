# ADR 0017 · Use one lossless codec for workspace recordings

**Decision.** The storage adapter owns a byte-to-byte `AudioCodec` contract. The composition root supplies one implementation to `SqliteTakeStore` for all reads and writes. Once workspaces are in use, assume one codec format for their lifetime. SQLite stores an opaque payload and the original WAV checksum. An incompatible format change can migrate existing payloads in a future release.

**Implementation.** The app currently uses `WavPackCodec`, which pipes bytes through `wavpack -hhx` and `wvunpack`. Lossless mode retains the original WAV wrapper, including headers and trailing chunks. Very high compression and extra encoder processing trade CPU time for a smaller workspace. Development setup pins WavPack 5.9.0. [Toolchain setup](../../README.md#wavpack-setup) · [WavPack command-line documentation](https://www.wavpack.com/wavpack_doc.html) · [WavPack 5.9.0 release](https://github.com/dbry/WavPack/releases/tag/5.9.0)

**Reason.** Depending on the codec contract lets the store keep its transaction and integrity checks when the implementation changes. Listening, audition, and export keep the same verified WAV contract. A portable Python library remains an option even if it costs more time or space. [ADR 0010](0010-local-sqlite-persistence.md) · [ADR 0011](0011-port-contracts.md)

**Verify before writing.** The store checks the supplied WAV against the revision's SHA-256. It encodes the file, decodes the result, and compares the reconstructed WAV byte for byte with the input. These checks finish before it opens the write transaction. A codec error or a verification failure reports `TakeReviewStorageError`.

**Write.** `SqliteTakeStore.register_take` inserts a take and its encoded original recording together. `SqliteTakeStore.record_repair` checks the exact parent in the same take and appends the encoded repair with its lineage in one transaction. SQLite rolls back a failed write and preserves the stored recordings and reviews. [SQLite persistence](0010-local-sqlite-persistence.md)

**Read.** Look up the recording by take ID and revision key. Restore it through the configured codec and verify the complete WAV's SHA-256 before returning bytes. Missing audio, codec failures, and checksum mismatches are reported through `TakeAudioUnavailable`, so the workbench can still show saved review evidence when the recording cannot be played. [ADR 0013](0013-offline-desktop-take-review.md)

**Schema.** Schema 5 replaces the prototype's WAV and encoding fields with a single payload field. It applies to databases with no recordings. A populated prototype database is left intact and requires a fresh workspace for this release. Schema 12 adds repair lineage alongside the existing audio payloads.

**Verification.** Exercise lossless restoration with original WAV bytes that include extra chunks. Storage tests cover registration, exact-revision reads with another codec, and rollback or rejection when a write fails. The desktop acceptance scenarios exercise audition and exact WAV export through the same application ports. [ADR 0012](0012-test-scope-and-quadrants.md) · [Acceptance scenarios](../../tests/acceptance/main/test_take_review.py)
