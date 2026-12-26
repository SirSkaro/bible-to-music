# ADR 0023 · Separate generation authority from evidence of its outcome

**Status.** [F10](../futures.md#f10-admit-generation-through-one-application-contract) implements a single generation admission path. [F11](../futures.md#f11-check-recording-integrity-at-the-right-boundary) implements the recording checks below. The producer agreed to the treatment of contradictory receipts below for [F12](../futures.md#f12-separate-financial-and-generation-evidence). That behavior remains to be implemented.

## Context

The first offline ledger could answer “Can I afford two more performances?” with a song passage, count and price. Recovery must also answer “Which approved performance did I ask this generator to produce?” A reservation alone cannot answer that question. [Combining the two application paths](../futures.md#f10-admit-generation-through-one-application-contract) could leave a settled operation protecting a passage plan forever.

The reverse problem also occurs. An accepted job may deliver all its recordings without a receipt. A confirmed debit can arrive while a recording is still missing. A single terminal status for the entire operation would make one answer stand in for several independent facts.

## Decision

Keep **one operation identity within the production run**. The [run](../../src/bible_music/domain/production_run.py) owns the decisions that must hold together when committing money and attempts. The application owns the sequence by which authority is obtained and exercised. Provider adapters translate the facts available from a specific generator. Storage makes each decision durable under contention.

| Question | Evidence or authority required |
| --- | --- |
| May I start this generation? | Admit the exact request for the current approval, song passage, generator, choice count and whole price. Persist that request and grant all required capacity together. A preview grants nothing. |
| May I send this quoted request now? | Consume the permission once for the matching admitted quote before sending. Keep the holds if the outcome is unknown. A restart cannot renew permission. |
| Was the work accepted? | Acceptance consumes the requested attempts. Only confirmed rejection before work or charge releases both holds. Silence proves neither. |
| What has it cost? | Count the admitted price on acceptance until a valid final receipt establishes the debit. Preserve the original terms. [Maximum and estimate rules](0002-replaceable-workflow-steps.md#offline-accounting-contract) |
| Is delivery finished? | Rejection ends delivery. For accepted work, require a known final set, possibly empty, and a saved take or confirmed permanent loss for every result. Settlement alone leaves delivery open. |
| Can I recover it? | Check outstanding work against the original generator and the evidence available to it. Resume may check an existing operation and retrieve missing results. It has no submission authority. |

**Scope of admission.** Keep capacity calculations usable independently in the domain. At the application boundary, admitting a new generation must leave enough information for recovery to identify it even when the provider's reply is lost. This applies to free speech as well as paid generation. Speech still needs attempts and recording capacity. A free local renderer need not implement remote price checks or polling. The producer has no current use case for holding attempts before deciding what to generate.

**One run per plan revision.** The first [admission](0010-local-sqlite-persistence.md#offline-generation) can use a named run that paid for artist work before a song existed. The [offer and command](0011-port-contracts.md) must agree about that choice. The run keeps its existing limits, charges and holds. Without a named run the plan acquires its own at first admission. Future requests use that association across changes of generator, arrangement and desktop session.

**Scope of history.** A completed operation remains in history. An outstanding operation may lack a provider job ID or a working recovery adapter. Neither condition grants another purchase. Listing history must work without checking credentials or pricing a new request. After deliberate [deletion of a finished plan](0010-local-sqlite-persistence.md#offline-generation), the ledger retains its financial history even though requests and recordings have been removed.

## Conflicting evidence

**Agreed direction for F12.** For an already accepted, identified job, a report can contain both a contradictory receipt and a valid final result set. Preserve the previous financial position and surface the discrepancy. Allow independently verified results for that same job to advance. A receipt above an **estimate** remains a real debit under ADR 0002. The conflicting case is a receipt above a **promised maximum** or one that contradicts a confirmed settlement.

For example, the [controlled Mureka recovery](../../tests/component/generation_adapter/test_mureka_generation.py) can return three expected result IDs and a $0.135000001 charge against a $0.135 maximum. Keep $0.135 calculated, flag the receipt and permit retrieval of those results if their origin is established. A mismatched job or conflicting final set fails that test of origin or consistency. Never attach another job's audio to this operation.

Decide which facts are admissible in the domain before committing the accepted changes together. A failed write still rolls back the transaction. Avoid catching a general validation error and retrying without the charge. Financial reconciliation remains a [separate opportunity](../production-opportunities.md#reconcile-a-production-run).

## Recording integrity

Delivery includes verifying the original before marking a result saved. A complete PCM download, a measurable edited mix and a byte-exact copy are different guarantees. Generation owns the provider's media contract and retries. The repair reader owns accepted local formats and duration. [Storage](0017-lossless-wavpack-storage.md) owns lossless restoration and checksum verification. The domain owns result identity and take lineage.

**F11 decision.** Share the [complete PCM check](../../src/bible_music/generation_adapter/pcm.py) within generation. WaveSpeed, fal and direct Mureka require one complete RIFF/WAVE original. A malformed reply leaves its identified result pending. Local speech requires the same audio integrity, but a failed render consumes the free attempt and has no remote copy to retrieve. Each path retains its own failure handling.

The byte count declared by the data chunk excludes its RIFF pad. A final whole frame can be followed by half a sample. Check the declared size against the frame size and walk the whole container, including metadata after the audio. Preserve the original bytes. This establishes structural completeness. It cannot establish whether the provider used a lossy source or returned the intended performance.

The [local repair reader](../../src/bible_music/storage_adapter/wav_import.py) also checks the frame size against the channels and sample width, and the byte rate against the sample rate and frame size. A false duration can invalidate a good join or admit one past the end. Repair also supports floating point, RF64 size overrides and trailing wrapper bytes. It measures the mix and explains errors to the producer. Generation requires the entire declared wrapper to match the response.

Keep the two frame equations local. Sharing them today would introduce a dependency between independent adapters or a new component for two arithmetic checks. Sharing the walkers would also couple different end conditions and RF64 handling. Reconsider a small independent format reader if a third consumer needs those facts or a format correction repeatedly changes both readers. Keep format decisions, recovery, duration and codec verification with their current owners.

## Consequences and verification

- One admission path removes the risk of creating work with no saved request. It costs more setup in examples that exercise actual generation. Keep pure budget arithmetic cheap to test.
- Keep [recovery ports](0011-port-contracts.md) narrow. A crash between consuming permission and sending can leave a hold for work the provider never received. Accept this risk to avoid a duplicate purchase.
- Test late compatible facts, conflicting identities, rejection, unknown acceptance, completion without settlement, settlement before delivery and deletion after completion. Replay controlled exchanges across restart. Verify that no recovery path can submit, even when the current generator preference changes.
- Revisit the boundary if the producer needs to reserve future capacity independently of an approved performance. That workflow would need explicit rules for who can consume the hold, when it expires and how to cancel it.
