# WaveSpeed as a third paid generator

**23 December 2026 · [4.6.6d.2](roadmap.md#466d-bounded-live-exploration) · One purchase complete · $0.07 spent.** WaveSpeed accepted trial credit for one O2 performance. A fresh process recovered the same WAV. **$0.93 remained.** [Purchase evidence](#one-live-purchase) · [Free discovery](#authenticated-discovery) · [Earlier comparison and fal observations](generation-provider-comparison.md#free-fal-checks)

**[4.6.6d.4 · Adapter implemented offline](#offline-adapter).** Its [dedicated O2 operation](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song) avoids relying on another model's default. This purchase establishes [trial access](https://wavespeed.ai/docs/account-levels) for this key and model on this date. [Prepaid credits never expire](https://wavespeed.ai/docs/how-pricing-works) and funding minima vary by payment method. Hold fal funding.

At list, one O2 song costs **$0.070**. Compared with [fal's advertised $0.045 with lyrics](https://fal.ai/models/mureka/api/generate/song/api), the premium is $18.25 for 730 performances, about $0.57 per keeper at 32 keepers. At five performances per keeper for the same 32, the premium falls to $4. These are usage costs alone. A shared wallet can reduce unused funds, but every generation, review and repair still needs its own authority.

## Authenticated discovery

**23 December 2026 Pacific.** The producer authorized discovery only. All authenticated traffic went to `api.wavespeed.ai`. The [balance](https://wavespeed.ai/docs/check-balance) stayed at $1.00 before, between and after the checks. No submission, media access, top-up or credential changes. The inputs used synthetic lyrics, a style prompt and a dummy prediction UUID.

| Check | Observed response | Consequence for the adapter |
| --- | --- | --- |
| [Catalog](https://wavespeed.ai/docs/list-models) | One exact match for `mureka-ai/mureka-o2/generate-song`, base price $0.07, dedicated POST path. No eligibility field on the entry. | Keep the route explicit. A catalog lookup need not be part of generation. |
| [One WAV](../tests/fixtures/replays/wavespeed/o2-one-wav.json) and [two WAVs](../tests/fixtures/replays/wavespeed/o2-two-wavs.json) | HTTP 200 and body code 200. Matching model, USD, numeric `price` and `discounted_price` both $0.07 for one and $0.14 for two. `discount_rate` was 100 both times. | The payable amount covers the **whole request**. Multiplying by the song count again would reserve $0.28 for two. The estimate shows no discount. |
| [Billing search](../tests/fixtures/replays/wavespeed/empty-billings.json) | Exact dummy UUID filter accepted. HTTP and body code 200, empty `items`, `page` 1, `has_more` false. | This key can search. An empty page supplies no settlement evidence. Check a real order and posting delay later. |
| [Result lookup](../tests/fixtures/replays/wavespeed/missing-prediction.json) | Same dummy UUID. HTTP and body code 404, message only, no `data`. | Access to a real job remains untested. A missing lookup alone cannot establish a failed purchase, release a reservation or justify resubmission. |

**Request shape.** Only `lyrics` is required. The catalog specifies integer `number_of_songs` from 1 to 3, default 1, and `output_format` of `mp3` (default), `wav` or `flac`. The other strings are `prompt`, `reference_id`, `vocal_id` and `melody_id`. There is no gender field. The 3,000 and 1,024 character limits appear in descriptions, without machine-readable `maxLength`. Validate the rendered text locally using the [published limits](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song). Pricing success gives no evidence about Unicode counting or acceptance of the lyrics.

**Cost and access limits.** [WaveSpeed pricing](https://wavespeed.ai/pricing) describes charges for generation. No balance change was visible for the discovery calls, including repeat checks. Successful polling and media retrieval remain unobserved. Neither the catalog nor the price response established whether trial credit can buy O2. [Key permissions](https://wavespeed.ai/docs/api-authentication) can also separate billing from prediction access. Avoid inferring either permission from the other.

**Offline evidence.** The four linked JSON files preserve the observed methods, URLs, bodies, status codes and response fields. Headers are omitted. The prediction UUID was synthetic from the outset. The [controlled transport](decisions/0003-replay-and-live-evaluation.md#controlled-provider-traffic) uses a synthetic bearer token. Use the two-song quote as evidence for interpreting totals.

## One live purchase

**23 December 2026 Pacific.** The producer approved a single O2 WAV using their arrangement of 2 Peter 2:1–3 and the prompt `electro swing`. The full request priced at $0.07. The exact four fields sent for pricing went to generation once. The submission echoed all 496 lyric characters, including the supplied line breaks, and the exact prompt. This was a direct API experiment outside the desktop. No top-up or retry. Further purchases require fresh authorization.

| Elapsed from sending | What came back | What the adapter should do |
| --- | --- | --- |
| About 1 s | [Created](../tests/fixtures/replays/wavespeed/o2-created.json). HTTP 200, envelope `code` 200, **task** `code` 0. Matching model, 32 lowercase hex characters in `id`, empty `outputs`. | Save the opaque prediction ID immediately. Construct the result URL on the known API origin from that ID. Never forward authorization to a URL supplied by a reply. |
| First search, about 1.1 s | [Debit while processing](../tests/fixtures/replays/wavespeed/o2-billing-queue.json). One `deduct` of $0.07. Order state `queue`, prediction status `processing`. Balance $1.00 → $0.93. | A charge can precede the music. Use the saved prediction ID verbatim in `prediction_uuids`. Match `prediction.model_uuid` to the **model path**. |
| About 15 and 25 s | [Processing](../tests/fixtures/replays/wavespeed/o2-processing.json) in a new process. Same ID and model. No echoed input on GET. | Keep the approved request locally. The prediction creation timestamp had more fractional digits on GET than on POST. Identify by ID. |
| About 35 s | [Completed](../tests/fixtures/replays/wavespeed/o2-completed.json). One HTTPS string in `outputs`, no song ID or `details`. [Same debit after completion](../tests/fixtures/replays/wavespeed/o2-billing-done.json). | For one requested song and exactly one result, use the prediction as the stable result identity. Save it before downloading. Keep the delivery URL transient. |
| About 78 s | Another process read the same completed prediction. Same link and byte-identical second download. One debit, no refund, balance still $0.93. | Reopen and read the original prediction. Retrieval consumed no second attempt. No additional charge was visible during this observation. |

**A billing row can change without a new charge.** Three filtered searches each returned one page with the same billing UUID, order UUID and prediction ID. These are three distinct identifiers. Between the first and second reads, `order.state` changed from `queue` to `done` and `prediction.status` from `processing` to `completed`. Both `updated_at` and `created_at` stayed fixed. `order.status` stayed empty. Deduplicate the money by billing UUID while still reading the latest state. Counting whole records would double the charge. Ignoring a known UUID or relying on `updated_at` would miss completion. A changed amount for the same debit warrants investigation. One success cannot establish finality or the timing of a separate refund.

**Recording.** Both direct GETs to `d2h7xmz5gqybh9.cloudfront.net` returned HTTP 200 and `audio/wav` without a redirect, authorization, cookie or query string. Anyone with the link could potentially fetch it. Keep it out of logs, saved progress and views. Restrict the destination to a verified HTTPS host and path. A new distribution needs review before trusting it. No expiry header appeared. We saw no link rotation in this short interval.

The complete 14,632,424-byte RIFF file contained 3,658,095 stereo frames of 16-bit PCM at 44,100 Hz, **82.95 seconds**. The [workspace codec](decisions/0017-lossless-wavpack-storage.md) compressed it to 8,164,816 bytes and restored every byte in memory. Only the producer's local copy lives under the ignored `audio-experiments/` folder. No workspace take was registered. This checks delivery and local preservation. Upstream encoding, lyric accuracy and musical suitability remain separate questions.

**Offline replay.** Start with [the one-song quote](../tests/fixtures/replays/wavespeed/o2-one-wav.json). Its response matched the live quote. The five linked exchanges substitute that example's synthetic lyrics and prompt, fictitious identifiers, key metadata, times and media path. They preserve the response shapes, timestamp precision and relationships across calls. Headers and the real recording are excluded. Serve a small synthetic WAV through the controlled transport and require a credential-free media GET. Repeat the completed response to test restart. Use the two billing snapshots to exercise independent reconciliation.

## Offline adapter

**23 December 2026 · 4.6.6d.4 · $0 spent.** [Component examples](../tests/component/generation_adapter/test_wavespeed_generation.py) replay the observed price, creation, processing, completion and dummy 404. The [HTTP fixture](../tests/fixtures/wavespeed_http.py) checks each serialized request over an in-memory socket. The following failure and recovery cases are synthetic. They establish how the adapter responds. Live availability, access and retention can change independently.

| Evidence | Effect on the original operation |
| --- | --- |
| Local preparation and preview | One performance. Validate the rendered section markers, repeated text, whitespace and Unicode code points. The preview needs no key. A request that already specifies a separate vocal preference has no WaveSpeed offer. |
| Complete discounted USD price for the expected model | Add the configured cost of required reads and preserve the full amount in [exact USD](roadmap.md#exact-usd-amounts). The offline composition supplies zero for reads. Unknown costs prevent an offer. The two-song response documents a whole-request total. This adapter accepts only one choice. |
| Missing access before submission, or refusal by the ledger | No generation POST. A failed free price check cannot substitute the list price. |
| Lost response, unexpected HTTP status, wrong model, malformed prediction ID or changed echoed input after sending | Preserve uncertainty and both holds. Resume without a saved prediction performs no credential lookup or speculative request. |
| One result for the saved prediction | Use the prediction ID as the single result ID. Save it before requesting media. Only an exact match for the expected job and model can supply a download. Each Resume makes at most one prediction query. |
| Provider reports failed, cancelled or timeout with an explicit empty result list | Finish delivery with one used attempt and the calculated cost. A network timeout, deletion, missing prediction, conflicting earlier result or inconclusive response keeps recovery open. |
| Interrupted retrieval | Read the same prediction with the current key in a fresh recovery. A new link is allowed for the same result. The observed distribution and a single WAV filename under `/output/` are required. Reject redirects, queries, untrusted paths, compressed media and incomplete PCM. The media GET carries no bearer token or cookie. |

[Pricing and recovery](../src/bible_music/generation_adapter/wavespeed_generation.py) never consult the wallet or billing history. The early and later billing snapshots remain evidence for [separate reconciliation](production-opportunities.md#reconcile-a-production-run). A debit appearing twice with changing order state cannot establish settlement finality. The [desktop demonstration](roadmap.md#466d-bounded-live-exploration) and live installation are separate steps.

## One approved arrangement through WaveSpeed

| Decision | Proposed behavior and evidence |
| --- | --- |
| Prepare offline | Use `GeneratorIdentity("wavespeed", "song", "mureka-o2")`. Render the approved placements. Count section markers, repeats and line breaks against **3,000** lyric characters. Reject overlong input without truncation or moving a cut. Preserve the approved prompt verbatim up to **1,024** characters. Check Unicode counting near the limit. |
| Direct the vocal | The [O2 schema](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song) offers a vocal reference ID but no separate gender preference. Keep the arrangement's voice assignments. Skip the [request-level vocal artist](decisions/0021-replaceable-artist-strategies.md#vocal-preference-during-request-preparation) and leave `lead_vocal` absent. Explain this in preview. An approved prompt can already describe a singer. Never append instructions or silently discard a required direction. |
| Inspect and authorize | Show a local estimate of $0.07 for one WAV. Send only after consent. Use the same four input fields for pricing and submission, shown below. Never send credentials or lyrics during local preview. |
| Submit once | The [application coordinator](decisions/0011-port-contracts.md) calls `SubmissionAuthority.begin_submission` with the exact admitted quote. Only after commit, send the request once using the configured credential. POST to `https://api.wavespeed.ai/api/v3/mureka-ai/mureka-o2/generate-song`. Validate the response envelope, prediction ID and reported model. Save the job promptly. A model mismatch after sending warrants investigation and may have cost money. |
| Recover | [Read the saved prediction](https://wavespeed.ai/docs/get-result) at `GET /api/v3/predictions/{id}/result` with at least two seconds between polls. Validate ID and model again. Keep unknown states pending. Distinguish provider terminal states (`failed`, `cancelled`, `timeout`, `deleted`) from a client timeout. Preserve accepted attempts and any prior result identities. Deletion can remove evidence of earlier success. |
| Register | Require one unambiguous performance. The observed single WAV had no song ID. Save the prediction as the sole result identity before download. Check that a refreshed link still represents the same choice. A second encoding does not earn a second take. |
| Lost submission reply | [WaveSpeed warns against retrying](https://wavespeed.ai/docs/errors-retries-timeouts). Hold money and attempts. [History](https://wavespeed.ai/docs/predictions-api) can aid investigation. Repeated submissions of the same words and prompt are legitimate, so time and content cannot safely identify the operation. Resume cannot purchase another song. |

This is the synthetic `input` from discovery, reused in the sanitized replays. The pricing request wraps it alongside `model_id`. Submission sends this object directly.

```json
{
  "lyrics": "[Verse]\nThe dawn lights the valley",
  "prompt": "Bright acoustic folk",
  "number_of_songs": 1,
  "output_format": "wav"
}
```

## What the producer can know about cost

1. **List price.** Preview one song at $0.07. The [published billing rules](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song) price by song count regardless of output format. The wallet balance and the production run's available budget answer different questions.
2. **Account estimate.** [POST /api/v3/model/price](https://wavespeed.ai/docs/pricing-api) with `model_id` equal to `mureka-ai/mureka-o2/generate-song` and the complete body above as `input`. Omitting input asks for a base price. An empty object can understate the cost. Check HTTP and application success, matching model, USD and a valid `discounted_price`. Zero is possible. A 100% payable rate means full price. Use exact decimals, include known mandatory read costs and reserve the exact sum. Unknown costs block submission. The server prices again at submission. Changed terms require inspection and fresh authorization.
3. **Accepted work.** Count the estimate against the run as calculated expenditure. A provider accepting one choice uses one attempt. Delivery can finish independently of billing. A zero account estimate still goes through quoted submission and consent. Paying out of signup credits can consume their value.
4. **Confirmed net cost.** [Search billings](https://wavespeed.ai/docs/check-billings) by exact prediction UUID, including both deductions and refunds. Read all pages, verify the prediction and model, deduplicate matching billing UUIDs and investigate conflicting records. Both kinds have positive amounts, precise to $0.000001. Subtract refunds from deductions. A receipt may lag. An empty result cannot prove zero. A first debit can be provisional. [Eligible failures can produce a separate refund](https://wavespeed.ai/docs/refund-policy).

**Worked case.** WaveSpeed accepts one song, posts a $0.07 debit, fails the task, then returns $0.07. The run has one used attempt and no take. Keep $0.07 calculated until the complete pair establishes a final zero net charge. Re-reading that pair leaves the same balance. A rejection before any work or charge would instead release the attempt. Keep a successful recording available even if billing access fails.

The [production run](../src/bible_music/domain/production_run.py) already supports this example if we wait for adequate evidence. Settlement is final. A later adjustment to a settled charge would require a new decision. The ledger represents millionths exactly. Retain calculated expenditure if a debit cannot be represented in whole billionths. Confirm how the provider signals finality before automating it.

## Where the architecture holds

- **Three paid implementations, one model.** Direct Mureka, fal and WaveSpeed implement [request preparation, quoted submission, recovery and retrieval](../src/bible_music/app/generation/ports/outbound.py) in `generation_adapter`. Speech uses the separate free path. Register each implementation by its own identity in [main](../src/bible_music/main/desktop.py). No provider switch in application or domain code. Keep provider and model distinct when comparing keeper rates.
- **Share the rendering decision.** [fal](../src/bible_music/generation_adapter/fal.py), [direct Mureka](../src/bible_music/generation_adapter/mureka.py) and [WaveSpeed](../src/bible_music/generation_adapter/wavespeed.py) call the [O2 placement renderer](../src/bible_music/generation_adapter/o2.py) independently. Each owns its limits, performance count, optional vocal direction and wire format. WaveSpeed and fal share a [bounded HTTPS exchange](../src/bible_music/generation_adapter/https.py) and [complete PCM WAV validation](../src/bible_music/generation_adapter/pcm.py). Authentication, trusted destinations and interpretation of a provider job remain specific to each route.
- **Check the approved terms.** Keep the [price check](../src/bible_music/app/generation/generation.py) separate from submission. A changed price or basis requires fresh consent. The [23 December decision](decisions/0022-provider-settings-and-credentials.md#provider-account-identity) leaves credential reuse to the adapter. Keep secrets out of quotes, saved state and display.
- **Separate later reconciliation.** [Resume](../src/bible_music/app/generation/generation.py) stops after the final recordings are saved or unavailable. The [domain example](../tests/unit/domain/test_generation_progress.py) already accepts a later receipt. A future read-only billing port can look up evidence for the saved provider and job, then use the [existing settlement path](../src/bible_music/app/production_runs/runs.py). No generation or recording access required to settle. Start with calculated spending if reliable finality is unavailable. Do not keep a passage locked for delayed billing.
- **Settings and composition.** [Key management](../src/bible_music/desktop_adapter/settings.py) currently names direct Mureka. Bind each installed provider's credential actions explicitly. Keep one global secret per provider, a workspace preference for future requests and current access for the original purchase. [Team roles](https://wavespeed.ai/docs/api-authentication) can separate prediction reads from itemized billing. A personal organization has different restrictions. A billing permission failure should leave playback and retrieval intact.

## Open questions before installation

**Purchase identity.** [Balance](https://wavespeed.ai/docs/check-balance) shows USD. The billing API names the key used. Neither identifies a stable organization. The [revised plan](roadmap.md#466d-bounded-live-exploration) needs no organization lookup or key rotation experiment. Preserve the saved prediction and any known result on access failure. Check how access errors differ from confirmed permanent loss. [Producer guidance](production-opportunities.md#recovery-after-a-credential-change)

**Original and privacy.** The producer accepts that anyone holding the link may retrieve the recording. Treat the WAV as delivered as the original and preserve it byte for byte. Its upstream encoding remains unknown. A valid WAV can contain decoded MP3 audio. I found no documented owner-only control equivalent to [fal's](https://fal.ai/docs/documentation/model-apis/file-access-controls). [Base64](https://wavespeed.ai/docs/base64-output) can still return URLs above 64 MiB, on failed fetches or after 24 hours. [Media can disappear within seven days](https://wavespeed.ai/docs/data-retention-policy). Actual expiry and renewal remain unobserved. Store the original promptly in the workspace. Check [input rights and processing terms](https://wavespeed.ai/static/terms) before using a translation.

**Recovery gap.** The offline adapter above still treats deletion as inconclusive. [Get Result](https://wavespeed.ai/docs/get-result) describes an explicit `deleted` response with the prediction ID and model as terminal. [4.6.6e.1](roadmap.md#466e-enable-the-selected-provider) will distinguish this from a failed lookup and preserve any result already identified.

## Smallest experiment and offline follow-through

1. **Done.** [Discovery](#authenticated-discovery) established the route, estimates and billing search access.
2. **Done.** [One approved purchase](#one-live-purchase) established trial access, early billing and recovery of one WAV. The $0.07 estimate matched this debit. [Pricing is recalculated at submission](https://wavespeed.ai/docs/pricing-api). Keep the estimate distinct from a guaranteed maximum.
3. **Done.** [Controlled HTTP](#offline-adapter) covers the purchase and retrieval contract. Exercise repeated billing pages with the future reconciliation feature.
4. **Done.** The [desktop scenarios](../tests/acceptance/main/test_wavespeed_generation.py) replay sanitized exchanges with a synthetic key and WAV. A discount, lost submission reply, truncated download and replacement key are scripted variations. [Recovery after reopening](roadmap.md#466d5-wavespeed-in-the-offline-desktop) yields one playable take for one submission and one attempt without settlement evidence. The installed desktop still submits speech only.

## Other work through one account

At 150 seconds each for 730 performances, [ElevenLabs Scribe V3](https://wavespeed.ai/docs/docs-api/elevenlabs/scribe-v3) with word timing and no keyterms lists **$0.025 each or $18.25 total**. [Whisper Turbo with timestamps](https://wavespeed.ai/docs/docs-api/wavespeed-ai/openai-whisper-turbo) lists $0.21 each or $153.30. Compare against local transcription on [held-out songs](workflows/listener-evaluation.md). Supply only neutral audio and identity, with no lyrics or vocabulary hints. Word timestamps alone establish neither accuracy on singing nor targeted review quality.

[Mureka stem separation](https://wavespeed.ai/docs/docs-api/mureka-ai/stem-song) takes MP3 or M4A. Explicit V1 costs $0.09 for WAV stems. Default V2 costs $1.05 and includes MIDI. Compare local separation first. I found no confirmed O2 operation for replacing just the faulty region. Keep [surgical repair](production-opportunities.md#recording-quality-and-surgical-repair), listening and generation independently selectable and billable even if the provider is shared.
