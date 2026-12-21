# Mureka API contract for song generation

**Reviewed 2026-12-18 · [Cycle 4.6.1](roadmap.md#461-provider-contract-research).** Settings and offline development can proceed. **Keep live submission disabled.** The public price includes a fraction of a cent, the minimum O2 batch is unspecified and the documented responses lack a task-level charge.

| Evidence | How to read this note |
| --- | --- |
| Published | Mureka states the behavior in its API reference, pricing or terms. A schema field can be optional. Only an explicit guarantee supports relying on a particular outcome. |
| Example | A provider sample illustrates one exchange. The examples below use invented values and synthetic lyrics. |
| Local | A Bible Music decision or an assumption to exercise offline. |
| Live | No observations. No account, credential, API traffic, downloads or charges. |

The [API platform](https://platform.mureka.ai/docs/en/faq.html) bills separately from the consumer website. Web experience motivated O2. [UseAPI](https://github.com/useapi/mureka-api) integrates through a third party. Use Mureka’s own contract for the adapter.

## What remains open

**Planning update · 2026-12-20.** This note describes direct Mureka and the current offline implementation. The producer chose [fal with O2](generation-provider-comparison.md) for the first experiment. Its queue, one-song output, pricing evidence and account access differ from this direct contract. The middle column below describes current safeguards. The producer has proposed [calculated expenditure](roadmap.md#466b-calculated-expenditure-and-price-estimates) for future live use even when a task-specific receipt is unavailable.

| Decision | Safe behavior today | Evidence that would change it |
| --- | --- | --- |
| 4.6.2 · Check a credential | Show local availability only. No documented sandbox or explicit free billing or task lookup found. | Published or written confirmation of a free read and its conditions, followed by a separately authorized check. |
| 4.6.3 · Choose the smallest batch | Use explicit counts in offline examples. Never silently accept the default. | Confirm the O2 minimum, whether `n=1` is honored and whether more than requested can be generated or charged. |
| 4.6.4 · Admit paid work | Block spending without a bound for the entire request and any necessary reads. | Applicable rate and effective period, billable quantity, rounding unit and timing, extras and any applicable taxes. Confirm free polling or bound its cost. |
| 4.6.4 · Settle work | Hold unresolved funds even after saving every recording. | Task-specific final debit or a documented rule that determines it, including partial delivery, failure and credits. |
| 4.6.5 · Resume with another key | Keep outstanding work if the original account cannot be established. | Confirm the account identifier persists across key rotation and the new key can access the original task. |
| 4.6.5 · Recover a lost submission reply | Preserve the hold. Never submit again on Resume. | Documented lookup by caller identity or provider reconciliation of the original request. |
| 4.6.5 · Recover a missing original | Retrieve available originals promptly. Retain uncertainty after a link failure. | Confirm O2 WAV availability, final result identity and completeness, task retention, link expiry origin and renewal terms. |

Prefer public documentation and a [separately authorized experiment](roadmap.md#466d-bounded-live-exploration) for the chosen provider. A successful trial can illustrate behavior but cannot establish a worst-case charge or a retry guarantee.

## Settings and account identity

**Published.** The [quickstart](https://platform.mureka.ai/docs/en/quickstart.html) describes dashboard API keys and bearer authentication at `https://api.mureka.ai`. [Query billing](https://platform.mureka.ai/docs/api/operations/get-v1-account-billing.html) returns an integer `account_id`, balances and totals in cents, and a concurrency limit. The [FAQ](https://platform.mureka.ai/docs/en/faq.html) counts concurrent generation tasks. One task can produce several performances.

**Local.** Follow [ADR 0022](decisions/0022-provider-settings-and-credentials.md). Saving a global key, selecting a workspace generator and opening a workspace make no requests. A configured key can still be invalid. A provider balance grants no authority to spend.

The [offline adapter](../src/bible_music/generation_adapter/mureka_http.py) exercises the assumption that integer `account_id` identifies the account across key changes. Verify this before live use. Bind the provider and account to the original operation before submission. Use the key checked for that action even if Settings changes in between. A changed or missing account must prevent polling under the replacement credential. Preserve the original job, reservation and local audio across changes in any workspace. Keep the bearer token out of SQLite, logs and recording downloads.

## Preparing the approved arrangement

Use [Lyrics to song](https://platform.mureka.ai/docs/api/operations/post-v1-song-generate.html) so the producer can inspect the exact words to be performed. The [changelog](https://platform.mureka.ai/docs/en/changelog.html) records the introduction of O2, output count and gender control.

| Input | Published schema | Local preparation rule |
| --- | --- | --- |
| `model` | Required. `mureka-o2` is listed. `auto` selects a regular model. | Send the explicit O2 identifier. Explain incompatibility before admission. |
| `lyrics` | Required string, at most 5,000 characters. | Check the rendered string including headings, line breaks and repeated words. Never truncate. |
| `prompt` | Optional string, at most 1,024 characters. | Preserve a fixed prompt verbatim, including whitespace. Keep vocal direction separate. |
| `gender` | Optional preference, `female` or `male`. Uploaded vocal characteristics take precedence. | Let the artist choose within the approval. A preference cannot guarantee who sings each line. |
| `n` | Integer, default 2, maximum 3. Billing depends on song count. No minimum stated. | Preview the explicit count. Reserve one attempt per requested performance. The example uses the default size. |
| Other controls | O2 excludes `vocal_id` and `melody_id`. The duration control is limited to `mureka-9.5`. | Omit duration and references. Keep streaming off. Defer [vendor controls](production-opportunities.md#generation-controls). |

**Example and limits.** The quickstart shows `[Verse]`. The [task response](https://platform.mureka.ai/docs/api/operations/get-v1-song-query-%7Btask_id%7D.html) can describe sections, lines and timings. Its section types do not define an input grammar. No guarantee was found for repeat syntax, simultaneous voices, echoes, exact text fidelity or Unicode counting rules. Spell out intentional repeats in order. Surface any fixed placement or voice that the adapter cannot express before spending. Keep the approved arrangement for comparison. Generated timings and lyrics cannot stand in for blind listening evidence.

**Offline implementation · 4.6.3.** The [renderer](../src/bible_music/generation_adapter/mureka.py) proposes `mureka-o2` with two performances and no duration or references. It places one line per Scripture placement under bracketed headings. Consecutive verse lines share a heading. Each chorus has its own heading and full words. A closing `[Refrain]` keeps the authorized text. Sections have one blank line between them. These are local conventions pending interoperability evidence. Count Python Unicode code points, including line breaks, without trimming or truncation. [Boundary examples](../tests/unit/generation_adapter/test_mureka.py)

Only a sequential Lead part is supported. An echo, overlap or other voice blocks preparation. The [offline artist](../src/bible_music/artist_adapter/vocals.py) varies the vocal preference by the parity of the song’s zero-based starting word position (even female, odd male). This repeatable heuristic does not interpret free prose. The producer sees the preference separately from the exact prompt. The adapter rejects an unsupported preference. The admitted request saves `lead_vocal` separately from the settings label. Map it to `gender` only when encoding the provider request. Preparation creates no HTTP body, credential lookup, operation or provider charge.

## Price and settlement

**Published.** The USD [pricing table](https://platform.mureka.ai/pricing) for **Song Generation → Lyrics to song** lists O2 at **$0.045 per song** on the displayed standard tiers. The [service agreement, §7](https://platform.mureka.ai/service_terms.pdf#page=5) allows price changes, addresses taxes and provides for no charge or an account credit when the provider fails to deliver a service. The [FAQ](https://platform.mureka.ai/docs/en/faq.html) describes nonrefundable purchases. Without independent evidence of a debit or credit, an accepted task keeps its calculated expenditure even if it fails.

**Local arithmetic at the listed rate, before any adjustments.** One song would be 4.5¢, two 9¢ and three 13.5¢. Rounding each of two songs up to 5¢ would give 10¢. Rounding the total up would give 9¢. Neither calculation establishes how Mureka bills. Even a two-song request could yield one billable result.

**Offline authority · 4.6.4.** The [ledger](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract) uses integer mills ($0.001). The [controlled example](../tests/acceptance/main/test_settings.py) supplies a 90-mill bound for a pair and separate evidence of a 45-mill settlement. It exercises a partial charge without inferring the price of any live request. Preserve the exact debit through restart and show $0.045. Finer charges would require revisiting the unit.

**Evidence gap.** The [task schema](https://platform.mureka.ai/docs/api/operations/get-v1-song-query-%7Btask_id%7D.html) supplies no final cost. [Billing](https://platform.mureka.ai/docs/api/operations/get-v1-account-billing.html) aggregates across the account. Activity in another workspace can move the same balance. Neither a balance delta, a task status nor a download count settles one operation. Keep synthetic settlement evidence at the application port. Do not invent a charge field in Mureka replies.

## Representative offline exchanges

These are **synthetic** examples for [controlled HTTP](decisions/0003-replay-and-live-evaluation.md#controlled-provider-traffic). Use the API origin above with `Authorization: Bearer synthetic-test-key` and JSON content type for the POST. Fail unexpected traffic. Each case runs independently unless it explicitly continues the same task.

**Account lookup.** A future `GET /v1/account/billing` returning HTTP 200 could have this body. It is outside the Settings scenario.

```json
{
  "account_id": 7001,
  "balance": 900,
  "total_recharge": 1000,
  "total_spending": 100,
  "concurrent_request_limit": 1
}
```

**Submit once.** Inspect the exact body of `POST /v1/song/generate`. The two songs exercise partial retrieval. The repeated line is intentional.

```json
{
  "lyrics": "[Verse]\nThe morning bell rings twice\nThe morning bell rings twice",
  "model": "mureka-o2",
  "prompt": "electro-swing, muted brass",
  "gender": "female",
  "n": 2,
  "stream": false
}
```

**HTTP 200.** Adapted from the [quickstart example](https://platform.mureka.ai/docs/en/quickstart.html), which uses `auto` and illustrates a different model. Keep the task ID as a string. The quickstart includes `trace_id` for troubleshooting. The `SongTask` schema omits it. Accept replies with or without it and never use it as the task ID.

```json
{
  "id": "8100",
  "created_at": 1790000000,
  "model": "mureka-o2",
  "status": "preparing",
  "trace_id": "synthetic-submit"
}
```

**Poll the known task.** `GET /v1/song/query/8100` can return another pending status before this synthetic HTTP 200. Use the same song IDs when repeating the response with a different order.

```json
{
  "id": "8100",
  "created_at": 1790000000,
  "finished_at": 1790000060,
  "model": "mureka-o2",
  "status": "succeeded",
  "choices": [
    {"index": 0, "id": "9101", "duration": 149000, "wav_url": "https://audio.invalid/9101.wav"},
    {"index": 1, "id": "9102", "duration": 156000, "wav_url": "https://audio.invalid/9102.wav"}
  ]
}
```

**Separate error case.** An HTTP 401 following the [documented error example](https://platform.mureka.ai/docs/en/quickstart.html) can look like this.

```json
{"error": {"message": "Invalid Authentication"}, "trace_id": "synthetic-auth"}
```

## Offline implementation · 4.6.5

[Scripted exchanges](../tests/fixtures/mureka.py) verify the HTTP method, absolute destination, authorization and JSON body of each standard-library request. The [client](../src/bible_music/generation_adapter/mureka_http.py) has no default transport. Each exchange returns a status and bytes or interrupts the call. Unexpected traffic fails the example. Account lookup takes place only after admission or when checking a known task. The key and temporary download links stay in memory.

[Submission](../src/bible_music/generation_adapter/mureka_generation.py) records the string task ID first. Resume uses a fresh account check and at most one task query for all missing recordings. A receipt can accompany a task check. Once every result is accounted for, recovery is complete even without one. The adapter treats a successful poll with exactly the requested number of distinct song IDs as a final set in these examples. It can refresh URLs for that set. A missing WAV, broken link, invalid set or failed task leaves the affected evidence unresolved. Confirm finality and retention before relying on this sequence live.

[Desktop examples](../tests/acceptance/main/test_settings.py) exercise interruption through restart. [Adapter cases](../tests/component/generation_adapter/test_mureka_generation.py) exercise the response variants. These cases supply all prices, account evidence and charges locally. The example IDs, keys and URLs carry no live authority.

## Interpreting replies and interruptions

The [task schema](https://platform.mureka.ai/docs/api/operations/get-v1-song-query-%7Btask_id%7D.html) defines the statuses below. Task timestamps use Unix seconds. Song durations use milliseconds. The right column describes **local policy** under [generation recovery](decisions/0002-replaceable-workflow-steps.md#generation-recovery).

| Evidence received | What the adapter can report safely |
| --- | --- |
| A valid task ID for the submission | Record acceptance and persist the job ID. Consume the requested attempts once. Count the whole price as [calculated expenditure](roadmap.md#466b-calculated-expenditure-and-price-estimates). |
| `preparing`, `queued`, `running`, `streaming` | Work is pending. Poll only the known task. No final result set yet. |
| `succeeded` with `choices` | Each song has a candidate identity in `choices[].id`. Scope it to the original operation. Save a complete stable set before retrieval. Reordering, duplicate delivery and changed URLs cannot create new takes. |
| Missing IDs, fewer unique choices than expected, a changed final set or an unknown state | Preserve prior evidence. Clarify partial delivery and finality before declaring results complete. Unknown results differ from a confirmed empty set. |
| `failed`, `timeouted`, `cancelled` | Preserve the provider’s explanation where safe. An accepted job still used its attempts. Resolve any results and financial effects separately. |
| No usable reply after sending the POST | No caller idempotency key or lookup without a task ID was found. Keep the reservation and attempt slots held. Disable automatic POST retries. Reopening and resuming must leave the submission count at one. |

The [error guide](https://platform.mureka.ai/docs/en/error-codes.html) distinguishes invalid input (400), authentication (401), region (403), rate or quota (429), and server problems (500, 503). A failed poll preserves prior acceptance. A retry suggestion cannot establish safe replay of a submission. The [duration rule](https://platform.mureka.ai/docs/api/operations/post-v1-song-generate.html) explicitly rules out task creation and charges for specified invalid duration combinations. O2 preparation omits that field. Avoid generalizing this guarantee to any status code alone. Only confirmed rejection before work with zero charge releases both holds.

## Keeping the original recording

**Published.** The [song result](https://platform.mureka.ai/docs/api/operations/get-v1-song-query-%7Btask_id%7D.html) describes 30-day links for `url`, lossless `wav_url` and lossless `flac_url`. The [streaming extension](https://platform.mureka.ai/docs/en/changelog.html) of five minutes after completion concerns `stream_url` alone. The [FAQ](https://platform.mureka.ai/docs/en/faq.html) says song downloads are free and stems cost extra. The schema does not guarantee a WAV for every O2 choice or specify task retention, renewed links or byte stability.

**Local restart example.** Save both result IDs, fetch `9101` without API authorization on the audio host, then interrupt retrieval of `9102`. Reopen and retrieve only the missing original. A forbidden or expired link alone leaves retrieval unresolved. Only confirmed permanent loss warrants an unavailable reason. If results can expire before the set is final, revisit the [progress contract](../src/bible_music/domain/generation_progress.py) before relying on delayed retrieval.

Keep the [original WAV in SQLite](decisions/0017-lossless-wavpack-storage.md) for offline audition, review and exact export. Do not replace it with a later rendition, convert lossy audio into a purported original or order stems. Reconsider a separate preview only if O2 delivery requires it. [Repair workflow](production-opportunities.md#recording-quality-and-surgical-repair)

### Rechecking the sources

The reference renders parts of its OpenAPI schema in the browser. Expand `SongGenerateReq`, `SongTask`, `Song` and `AccountBillingResp`. The reviewed public documentation loaded `theme.DTqbq2sT.js` and the pricing page used `pricing-BLFOesNo.js`. These asset names identify the reviewed material and can change. Recheck the current pages before [live verification](roadmap.md#466-live-verification). Record dated, sanitized observations separately from these examples.
