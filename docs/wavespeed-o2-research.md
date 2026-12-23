# WaveSpeed as a third paid generator

**22 December 2026 · [4.6.6d](roadmap.md#466d-bounded-live-exploration) · Public research · $0 spent.** No account access, inference or recording. This is a proposal. The producer has $1 in signup credit and saw a $10 minimum in fal checkout. [Earlier comparison and fal observations](generation-provider-comparison.md#free-fal-checks)

**Investigate WaveSpeed before funding fal.** WaveSpeed publishes a [dedicated O2 operation](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song). This removes the ambiguity of selecting O2 on a route whose default is another model. [Keys work before a top-up](https://wavespeed.ai/docs/api-authentication), but some models require a paid organization. [Trial eligibility](https://wavespeed.ai/docs/account-levels) for O2 remains open even if a price query works. [Prepaid credits never expire](https://wavespeed.ai/docs/how-pricing-works) and funding minima vary by payment method.

At list, one O2 song costs **$0.070**. The trial could cover 14 if eligible. Compared with [fal's advertised $0.045 with lyrics](https://fal.ai/models/mureka/api/generate/song/api), the premium is $18.25 for 730 performances, about $0.57 per keeper at 32 keepers. At five performances per keeper for the same 32, the premium falls to $4. These are usage costs alone. A shared wallet can reduce unused funds, but every generation, review and repair still needs its own authority.

## One approved arrangement through WaveSpeed

| Decision | Proposed behavior and evidence |
| --- | --- |
| Prepare offline | Use `GeneratorIdentity("wavespeed", "song", "mureka-o2")`. Render the approved placements. Count section markers, repeats and line breaks against **3,000** lyric characters. Reject overlong input without truncation or moving a cut. Preserve the approved prompt verbatim up to **1,024** characters. Check Unicode counting near the limit. |
| Direct the vocal | The [O2 schema](https://wavespeed.ai/docs/docs-api/mureka-ai/mureka-o2/generate-song) offers a vocal reference ID but no separate gender preference. Keep the arrangement's voice assignments. Skip the [request-level vocal artist](decisions/0021-replaceable-artist-strategies.md#vocal-preference-during-request-preparation) and leave `lead_vocal` absent. Explain this in preview. An approved prompt can already describe a singer. Never append instructions or silently discard a required direction. |
| Inspect and authorize | Show a local estimate of 70 mills for one WAV. Send only after consent. Use the same four input fields for pricing and submission, shown below. Never send credentials or lyrics during local preview. |
| Submit once | Send only the exact admitted request once using the configured credential. POST to `https://api.wavespeed.ai/api/v3/mureka-ai/mureka-o2/generate-song`. Validate the response envelope, prediction ID and reported model. Save the job promptly. A model mismatch after sending warrants investigation and may have cost money. |
| Recover | [Read the saved prediction](https://wavespeed.ai/docs/get-result) at `GET /api/v3/predictions/{id}/result` with at least two seconds between polls. Validate ID and model again. Keep unknown states pending. Distinguish provider terminal states (`failed`, `cancelled`, `timeout`, `deleted`) from a client timeout. Preserve accepted attempts and any prior result identities. Deletion can remove evidence of earlier success. |
| Register | Check the actual shape of `outputs` and optional `details`. Require one unambiguous performance. If no song ID is supplied, the prediction can identify the sole choice within the operation. Save that result identity before download. Check that a refreshed link still represents the same choice. A second encoding does not earn a second take. |
| Lost submission reply | [WaveSpeed warns against retrying](https://wavespeed.ai/docs/errors-retries-timeouts). Hold money and attempts. [History](https://wavespeed.ai/docs/predictions-api) can aid investigation. Repeated submissions of the same words and prompt are legitimate, so time and content cannot safely identify the operation. Resume cannot purchase another song. |

This illustrative request uses synthetic words and omits authentication.

```json
{
  "lyrics": "[Verse]\nThe dawn lights the valley",
  "prompt": "Bright acoustic folk",
  "number_of_songs": 1,
  "output_format": "wav"
}
```

## What the producer can know about cost

1. **List price.** Preview one song at $0.07. WAV has no documented premium. The effective rate, cost of required reads and trial restrictions need checking. The wallet balance and the production run's available budget answer different questions.
2. **Account estimate.** [POST /api/v3/model/price](https://wavespeed.ai/docs/pricing-api) with `model_id` equal to `mureka-ai/mureka-o2/generate-song` and the complete body above as `input`. Omitting input asks for a base price. An empty object can understate the cost. Check HTTP and application success, matching model, USD and a valid `discounted_price`. Zero is possible. A 100% payable rate means full price. Use exact decimals, include known mandatory read costs and round **up once** to mills. Unknown costs block submission. The server prices again at submission. Changed terms require inspection and fresh authorization.
3. **Accepted work.** Count the estimate against the run as calculated expenditure. A provider accepting one choice uses one attempt. Delivery can finish independently of billing. A zero account estimate still goes through quoted submission and consent. Paying out of signup credits can consume their value.
4. **Confirmed net cost.** [Search billings](https://wavespeed.ai/docs/check-billings) by exact prediction UUID, including both deductions and refunds. Read all pages, verify the prediction and model, deduplicate matching billing UUIDs and investigate conflicting records. Both kinds have positive amounts, precise to $0.000001. Subtract refunds from deductions. A receipt may lag. An empty result cannot prove zero. A first debit can be provisional. [Eligible failures can produce a separate refund](https://wavespeed.ai/docs/refund-policy).

**Worked case.** WaveSpeed accepts one song, posts a $0.07 debit, fails the task, then returns $0.07. The run has one used attempt and no take. Keep $0.07 calculated until the complete pair establishes a final zero net charge. Re-reading that pair leaves the same balance. A rejection before any work or charge would instead release the attempt. Keep a successful recording available even if billing access fails.

The [production run](../src/bible_music/domain/production_run.py) already supports this example if we wait for adequate evidence. Settlement is final. A later adjustment to a settled charge would require a new decision. For a sub-mill amount retain the calculated cost and flag the discrepancy until exact settlement is supported. Confirm how the provider signals finality before automating it.

## Where the architecture holds

- **Three paid implementations, one model.** Direct Mureka, fal and WaveSpeed can implement [request preparation, quoted submission, recovery and retrieval](../src/bible_music/app/generation/ports/outbound.py) in `generation_adapter`. Speech uses the separate free path. Register each implementation by its own identity in [main](../src/bible_music/main/desktop.py). No provider switch in application or domain code. Keep provider and model distinct when comparing keeper rates.
- **Share the rendering decision.** [fal](../src/bible_music/generation_adapter/fal.py) builds on [direct Mureka preparation](../src/bible_music/generation_adapter/mureka.py). Extract the common O2 section and placement renderer when adding WaveSpeed. Keep lyric limits, vocal controls, request count and wire format with the route that offers them. Share complete PCM WAV checks where identical. Leave account, network, retry, download and billing policies provider-specific. A universal HTTP job superclass would couple unrelated changes.
- **Check the approved terms.** Keep the [price check](../src/bible_music/app/generation/generation.py) separate from submission. A changed price or basis requires fresh consent. The [23 December decision](decisions/0022-provider-settings-and-credentials.md#provider-account-identity) leaves credential reuse to the adapter. Keep secrets out of quotes, saved state and display.
- **Separate later reconciliation.** [Resume](../src/bible_music/app/generation/generation.py) stops after the final recordings are saved or unavailable. The [domain example](../tests/unit/domain/test_generation_progress.py) already accepts a later receipt. A future read-only billing port can look up evidence for the saved provider and job, then use the [existing settlement path](../src/bible_music/app/production_runs/runs.py). No generation or recording access required to settle. Start with calculated spending if reliable finality is unavailable. Do not keep a passage locked for delayed billing.
- **Settings and composition.** [Key management](../src/bible_music/desktop_adapter/settings.py) currently names direct Mureka. Bind each installed provider's credential actions explicitly. Keep one global secret per provider, a workspace preference for future requests and current access for the original purchase. [Team roles](https://wavespeed.ai/docs/api-authentication) can separate prediction reads from itemized billing. A personal organization has different restrictions. A billing permission failure should leave playback and retrieval intact.

## Open questions before installation

**Purchase identity.** [Balance](https://wavespeed.ai/docs/check-balance) shows USD. The billing API names the key used. Neither identifies a stable organization. The [revised plan](roadmap.md#466d-bounded-live-exploration) needs no organization lookup or key rotation experiment. Observe the prediction and result identifiers and how access errors differ from confirmed permanent loss. [Producer guidance](production-opportunities.md#recovery-after-a-credential-change)

**Original and privacy.** WaveSpeed describes re-uploading the audio to its CDN. Verify the source of the WAV, actual host, access controls, link renewal, exact bytes across restart and complete PCM frames. A valid WAV can contain decoded MP3 audio. A second identical download only proves stability. I found no documented owner-only control equivalent to [fal's](https://fal.ai/docs/documentation/model-apis/file-access-controls). [Base64](https://wavespeed.ai/docs/base64-output) can still return URLs above 64 MiB, on failed fetches or after 24 hours. Treat links as sensitive, verify destinations, forbid redirects and keep API authorization off the CDN. [Media can disappear within seven days](https://wavespeed.ai/docs/data-retention-policy). Store the original promptly in the workspace. Check [input rights and processing terms](https://wavespeed.ai/static/terms) before using a translation.

## Smallest experiment and offline follow-through

1. With separate authorization, check account access, [model schema](https://wavespeed.ai/docs/list-models), read costs and prices for one and two WAV songs using synthetic words. Expect $0.07 and $0.14 before discounts. Check eligibility independently. No inference during discovery.
2. With explicit approval for the material and spend, submit one song once. Record the prediction ID privately, interrupt, reopen and read the same prediction. Inspect format and billing. Stop on a missing reply or unexpected terms. No second purchase to test failure, refunds or retries. Strip secrets, private inputs and links from replays.
3. Exercise exact HTTP traffic through a dedicated fixture like the [fal examples](../tests/component/generation_adapter/test_fal_generation.py). Check length boundaries, unchanged prompt, missing gender field, changed discount, denied access, partial replies, repeated billing pages, wrong task, unexpected outputs and truncated media at the lowest applicable scope.
4. Demonstrate one [desktop scenario](../tests/acceptance/main/test_fal_generation.py) with a pending download, a changed generator preference and successful recovery after reopening. Assert one submission, one attempt and one locally playable take while the receipt is delayed. Keep production wiring separate from controlled provider exchanges.

## Other work through one account

At 150 seconds each for 730 performances, [ElevenLabs Scribe V3](https://wavespeed.ai/docs/docs-api/elevenlabs/scribe-v3) with word timing and no keyterms lists **$0.025 each or $18.25 total**. [Whisper Turbo with timestamps](https://wavespeed.ai/docs/docs-api/wavespeed-ai/openai-whisper-turbo) lists $0.21 each or $153.30. Compare against local transcription on [held-out songs](workflows/listener-evaluation.md). Supply only neutral audio and identity, with no lyrics or vocabulary hints. Word timestamps alone establish neither accuracy on singing nor targeted review quality.

[Mureka stem separation](https://wavespeed.ai/docs/docs-api/mureka-ai/stem-song) takes MP3 or M4A. Explicit V1 costs $0.09 for WAV stems. Default V2 costs $1.05 and includes MIDI. Compare local separation first. I found no confirmed O2 operation for replacing just the faulty region. Keep [surgical repair](production-opportunities.md#recording-quality-and-surgical-repair), listening and generation independently selectable and billable even if the provider is shared.
