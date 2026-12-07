# Bible Music feature roadmap

## Available today

The desktop workbench can open a prepared replay containing a reference to an exact WAV, the expected lyric placements, and a recorded listener observation. It checks for a match or a uniquely located single-word omission and shows an inconclusive result for ambiguous or more complex differences. When the observed words around an omission have usable timing, it offers an inferred audition window. You can play the WAV, save the review locally, and reopen it. The bundled examples cover an authorized repeated chorus and a single terminal chorus. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

Passage-boundary preview is also available through the application layer. It validates proposed and pinned cuts, including the final endpoint. [Passage planning decision and examples](decisions/0004-song-passages-and-creative-authority.md)

The producer can import an original WAV with its arrangement and reopen the take by ID in a later desktop session. A deliberate review uses local Whisper large-v2 on CPU. The blind listener receives the verified audio and a neutral ID, and the app compares the returned words and timings with the arrangement. The producer can reopen the saved observation and audition findings on the exact registered WAV after a restart. The desktop also supports one-off review from a prepared manifest. [Import and review a WAV](../README.md#listen-to-one-original-wav)

## First evaluation on producer-labeled music

Import one producer-labeled take with a known omission and deliberately run the listener. Keep the expected lyrics and the producer’s notes out of the listener input. Check whether the review identifies the correct occurrence and whether the audition window lets the producer hear and judge the surrounding phrase. Use clean takes and intentional chorus repeats for follow-up evaluation. Pronunciation and musical quality belong to later targeted listening. [Listener evaluation](workflows/listener-evaluation.md)

Live listener calls are reserved for deliberately initiated evaluation or production runs. Automated tests and the offline gate use recorded observations and listener doubles. A future billable listener needs the production run’s cost reservation and recovery rules before submission. [Offline verification](decisions/0003-replay-and-live-evaluation.md) · [Paid work and recovery](decisions/0002-replaceable-workflow-steps.md)

## Follow-on slices

| Stage | Producer outcome |
| --- | --- |
| Manage workspace audio | Copy and verify imported WAVs in the workspace. Store generated takes and repairs there as exact audio revisions. Move or back up the workspace as a unit, and let producers export WAVs wherever they choose. Use **Locate WAV…** to recover older reviews that reference external files. |
| Review a generated take | Browse imported and generated takes by song passage, open a take with its existing arrangement, and find saved reviews by audio revision. Audition findings on the exact workspace WAV. With take browsing and review history available, retire **Open replay…** from the producer workflow. The workbench assigns review IDs. [Prepared replay decision](decisions/0013-offline-desktop-take-review.md#prepared-replay) |
| Review multiple omissions | Find multiple dropped words or phrases in the same take when the evidence identifies their locations. Show each finding in arrangement order and let the producer play its audition window on the exact audio revision. Keep findings visible when timing is unavailable, and report ambiguous locations as inconclusive. |
| Review wrong and extra lyrics | Show substitutions and unplanned words or lines, including what the arrangement called for and what the listener heard. Offer an audition window when the evidence supports one. |
| Review echoes and overlapping vocals | Account for intentional echoes and simultaneous vocal parts when checking the arrangement. Identify the intended part for each finding and flag uncertainty when the full mix makes it unclear who sang a word. |
| Repair and re-review | Bring in a repaired WAV as a new audio revision of the same take. Review the full mix and audition the edit joins. Add targeted listening when there are labeled pronunciation or other rubric examples to judge it against. |
| Choose and export a keeper | Compare eligible revisions for the same song passage, audition finalists, and export the exact chosen WAV. |
| Track and limit storage | Show workspace storage used, remaining capacity under the producer’s limit, and usage by passage plan. Estimate the space needed for imports, generation, and repairs, including temporary files. Check the workspace limit and available disk space before starting work, and explain when storage prevents it. |
| Delete production data | Preview the arrangements, takes, audio revisions, reviews, and keeper selections affected by deleting a passage plan or selected take. Show how much space the deletion would reclaim, preserve audio still referenced elsewhere in the workspace, and require the producer to confirm the deletion. |

Passage planning, arrangement, and generation are a parallel track for producing new songs. The first live review can use a song the producer has already recorded. [Production workflow](workflows/production.md)

## Produce songs from a brief

The user can ask for a source passage in a specific translation with a single chorus at the end or a repeated chorus. The automated producer preserves those choices and handles the decisions the user delegates, such as song boundaries, genre, and the generation prompt. It validates the passage plan and arrangements, generates takes, and reviews each candidate on its exact audio revision. It can repair a take or try another performance within the run's spend and attempt limits and the workspace storage limit.

The completed run presents eligible finalists for each song passage. The user can audition them, choose a keeper, and export the exact WAV. If a limit is reached, the run returns the eligible finalists it has and explains why it stopped. [Creative authority](decisions/0004-song-passages-and-creative-authority.md) · [Production workflow](workflows/production.md)
