# Bible Music feature roadmap

## Available today

The desktop workbench opens a registered take by ID from SQLite. A deliberate review uses local Whisper large-v2 on CPU. The blind listener receives the verified WAV and a neutral ID, and the app compares the observed words with the arranged placements. It checks for a match or a uniquely located single-word omission, offers an inferred audition window when neighboring words have timings, and marks ambiguous or more complex differences as inconclusive. The workbench saves the review and gives the producer an ID to reopen it after restart. [Try the offline review screen](../README.md#try-the-offline-take-review-screen)

Passage-boundary preview is also available through the application layer. It validates proposed and pinned cuts, including the final endpoint. [Passage planning decision and examples](decisions/0004-song-passages-and-creative-authority.md)

The workspace database holds recordings with their takes and reviews. New recordings use lossless WavPack in SQLite. The workbench can reopen and audition an exact WAV after the closed database moves and export it from a saved review. [Workspace audio](decisions/0013-offline-desktop-take-review.md#workspace-audio) · [Lossless storage](decisions/0017-lossless-wavpack-storage.md)

The workbench browses registered takes by song passage and shows the arrangement and saved review history for the selected take's audio revision. Opening a review loads its recorded evidence for audition on the exact WAV. [Desktop review](decisions/0013-offline-desktop-take-review.md#review-a-registered-take)

## First evaluation on producer-labeled music

Start with a registered producer-labeled take with a known omission and deliberately run the listener. Keep the expected lyrics and the producer’s notes out of the listener input. Check whether the review identifies the correct occurrence and whether the audition window lets the producer hear and judge the surrounding phrase. Use clean takes and intentional chorus repeats for follow-up evaluation. Pronunciation and musical quality belong to later targeted listening. [Listener evaluation](workflows/listener-evaluation.md)

Live listener calls are reserved for deliberately initiated evaluation or production runs. Automated tests and the offline gate use recorded observations and listener doubles. A future billable listener needs the production run’s cost reservation and recovery rules before submission. [Offline verification](decisions/0003-replay-and-live-evaluation.md) · [Paid work and recovery](decisions/0002-replaceable-workflow-steps.md)

## Follow-on slices

| Stage | Producer outcome |
| --- | --- |
| Review multiple omissions | Find multiple dropped words or phrases in the same take when the evidence identifies their locations. Show each finding in arrangement order and play the audition window for the finding the producer selects. Keep findings visible when timing is unavailable, and report ambiguous locations as inconclusive. |
| Review wrong and extra lyrics | Show substitutions and unplanned words or lines, including what the arrangement called for and what the listener heard. Offer an audition window when the evidence supports one. |
| Review echoes and overlapping vocals | Account for intentional echoes and simultaneous vocal parts when checking the arrangement. Identify the intended part for each finding and flag uncertainty when the full mix makes it unclear who sang a word. |
| Repair and re-review | Let the take record the repaired WAV as a new audio revision linked to its parent. Review the full mix and audition the edit joins. Reopen the earlier review and audition the original WAV after repair. Add targeted listening when there are labeled pronunciation or other rubric examples to judge it against. |
| Choose and export a keeper | Compare eligible revisions for the same song passage, audition finalists, and export the exact chosen WAV. |
| Track and limit storage | Show workspace storage used, remaining capacity under the producer’s limit, and usage by passage plan. Estimate the space needed for generation and repairs, including temporary files. Check the workspace limit and available disk space before starting work, and explain when storage prevents it. |
| Delete production data | Preview the arrangements, takes, audio revisions, reviews, and keeper selections affected by deleting a passage plan or selected take. Show how much space the deletion would reclaim, preserve audio revisions still needed by other retained records, and require the producer to confirm the deletion. |

Passage planning, arrangement, and generation are a parallel track for producing new songs. Evaluation can use a workspace seeded with a producer-labeled take. [Production workflow](workflows/production.md)

## Produce songs from a brief

The user can ask for a source passage in a specific translation with a single chorus at the end or a repeated chorus. The automated producer preserves those choices and handles the decisions the user delegates, such as song boundaries, genre, and the generation prompt. It validates the passage plan and arrangements, generates takes, and reviews each candidate on its exact audio revision. It can repair a take or try another performance within the run's spend and attempt limits and the workspace storage limit.

The completed run presents eligible finalists for each song passage. The user can audition them, choose a keeper, and export the exact WAV. If a limit is reached, the run returns the eligible finalists it has and explains why it stopped. [Creative authority](decisions/0004-song-passages-and-creative-authority.md) · [Production workflow](workflows/production.md)
