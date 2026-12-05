# Bible Music feature roadmap

## Available today

The desktop workbench can open a prepared replay containing a reference to an exact WAV, the expected lyric placements, and a recorded listener observation. It checks for a match or a uniquely located single-word omission and shows an inconclusive result for ambiguous or more complex differences. When the observed words around an omission have usable timing, it offers an inferred audition window. You can play the WAV, save the review locally, and reopen it. The bundled examples cover an authorized repeated chorus and a single terminal chorus. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

Passage-boundary preview is also available through the application layer. It validates proposed and pinned cuts, including the final endpoint. [Passage planning decision and examples](decisions/0004-song-passages-and-creative-authority.md)

## Live review of one real WAV

Use one original WAV with a known omitted word. Supply the expected lyrics in performance order, including any intentional chorus repeat. In domain terms, the **take** is the performance, the **audio revision** identifies the exact WAV, and the **arrangement** describes what should be sung and where.

1. Give the live listener the WAV and an arbitrary label such as `clip-042`. The app keeps the expected lyrics and the producer’s answer key separate from the listener input.
2. Have the listener report the words it heard and any available timing. Bind that observation to the exact audio revision and compare it with the arrangement using the existing review policy.
3. Surface the uniquely located omission. Offer an inferred audition window when both neighboring words have usable timing. Show an inconclusive result when the comparison is ambiguous, and let the producer check the result against their notes.
4. Retain the observation and its listener provenance so the exact review can be replayed offline. Use recorded evidence for repeatable acceptance checks and the real WAV for evaluating listener quality.

The desktop supports this workflow with local Whisper large-v2 on CPU. The next evaluation needs a producer-labeled original WAV to check both the omission and the usefulness of its audition window. Pronunciation and musical quality belong to later targeted listening. [Try live review](../README.md#listen-to-one-original-wav) · [Listener evaluation](workflows/listener-evaluation.md) · [Offline verification](decisions/0003-replay-and-live-evaluation.md)

## Follow-on slices

| Stage | Producer outcome |
| --- | --- |
| Review more real takes | Import recordings with their arrangements from the desktop. Evaluate a clean take and takes with repeated and terminal choruses to learn where findings are reliable. |
| Repair and re-review | Bring in a repaired WAV as a new audio revision of the same take. Review the full mix and audition the edit joins. Add targeted listening when there are labeled pronunciation or other rubric examples to judge it against. |
| Choose and export a keeper | Compare eligible revisions for the same song passage, audition finalists, and export the exact chosen WAV. |

Passage planning, arrangement, and generation are a parallel track for producing new songs. The first live review can use a song the producer has already recorded. [Production workflow](workflows/production.md)
