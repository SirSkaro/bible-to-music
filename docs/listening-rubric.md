# Review a Bible Music take

The workbench screens a blind review now. The worksheet below develops the producer's criteria for [targeted listening](roadmap.md#targeted-listening). A useful entry answers “What did you hear, why did it matter for memorization, and what did you do with this take?” A short pair of recordings with a clear difference can teach more than a page of adjectives.

## Built-in screening

**Revision 1** uses the listener's saved report and its comparison with the arrangement the take performed. The review identifies the recording, listener and evidence source. The rubric shown under **Current rubric** explains what that evidence establishes today. Opening a review costs no additional listen.

| Criterion | What the producer can conclude |
| --- | --- |
| Transcript | **Agrees** when the reported words match the arranged performance. **Differs** for located omissions, substitutions or extra lyrics with no unresolved regions. **Inconclusive** when the comparison cannot locate a difference reliably or some words have several plausible alignments. |
| Memorization | **Unassessed.** Even an unexpected echo could reinforce the intended words. Ask what someone would learn to sing. |
| Pronunciation | **Unassessed.** A listener can report the expected spelling while missing a consonant. |
| Musical quality | **Unassessed.** The reported words leave out melody and delivery. |

**Inconclusive** means the comparison was attempted. **Unassessed** means this rubric leaves that question open given only a transcript. A clear substitution can still be worth auditioning beside an ambiguous echo. Select each finding for its own question. With no reliable location, check the whole recording.

Screening gives no eligibility decision or score. [Manual rubric reviews](domain/conditional-authority.md#judge-compare-and-choose) remain separate. [Executable examples](../tests/unit/domain/test_blind_screening.py) · [Why the screening is computed on open](decisions/0013-offline-desktop-take-review.md#screening-a-blind-review)

## Using the rubric on a take

Listen to the complete mix. For an ambiguous passage, audition the surrounding phrase. Use a vocal stem as supplementary evidence when available. Record the exact revision, what was audible, the expected placement, the evidence source and a time window with its precision. Mark a criterion unscored until the producer supplies its decision rule. Apply only the producer’s recorded rules to eligibility and ranking. Keep the producer’s final choice separate from the review.

## What a criterion can establish

For automated screening, start with the question the producer needs answered. Keep four choices independent as the examples grow. Introduce structure when it changes an assessment or a decision.

| Choice | Example |
| --- | --- |
| Subject | Transcript agreement and pronunciation are separate questions about the same phrase. |
| Form of judgment | Agreement may be categorical. A reviewer might rate a hook on a scale or describe how the ending serves the text. Leave an unanswered question open. |
| Consequence | A requirement can govern eligibility, a preference can influence ranking, and a quality worth preserving can inform repair. Preserving the author's meaning can be mandatory **and** require interpretation in context. |
| Sufficient evidence and authority | A blind comparison can establish that the reported words match. Establishing pronunciation may require targeted listening. The producer decides which judgments can exclude a recording. |

For example, the reviewer might hear an abrupt ending, explain how it reinforces a warning and consider it a strength. Preserve that explanation alongside a holistic ranking score. There is no agreed formula for deriving the score from individual ratings.

**Producer decisions.** In the planned screening workflow, a producer may pass over a song after thirty seconds or overturn a rejection without supplying a reason. An automated judgment needs attributable evidence and an explanation. Record only the listening actually established. A choice alone cannot attest to a complete mix or checked repair joins. The [current manual review requirements](domain/conditional-authority.md#judge-compare-and-choose) remain in place pending 5.3.4.

## One entry per judgment

| Field | What to record |
| --- | --- |
| Criterion and context | Name the issue and the arrangement or style in which it matters. |
| Audible cue | Describe what a listener should attend to in the final mix. Include an acceptable counterexample when a similar sound would be intentional. |
| Example | Give a neutral recording ID, its revision and the verified phrase window. Mark timing unknown until someone has checked it. |
| Producer decision | Record keep, repair, try another take, or audition again. State what tipped the decision. Identify any rule that makes a take ineligible, and any preference that only affects ranking. |
| Uncertainty | State when to listen in context, consult an isolated vocal, or leave the call for the producer. Record what the mix actually supports. |

Copy this entry when voluntarily supplying a teaching example. Leave a missing human judgment open.

```yaml
criterion:
context:
listen_for:
acceptable_counterexample:
teaching_recording_id:
audio_revision:
audition_window:
producer_decision:
reason:
ranking_or_eligibility_effect:
```

## Two starting examples from the project

- **“Fulfillment.”** The producer heard “foo-fillment” even though a transcriber might return the expected spelling. A targeted listener should report how the transition into the second syllable sounds and where to audition it. The missing consonant, attempted edit and exact audio revision are different evidence. Add a labeled original/edited pair if available. The severity cutoff and whether a particular edit works are the producer's labels.
- **Echo or missing lead?** An echo can be planned in an arrangement. Listen for whether the intended lead words remain intelligible while the backing part repeats them. An example where both lines are audible and one where a key word disappears would give this criterion a concrete boundary.

## What would someone learn to sing?

The producer wants a learner to recall the Scripture word for word. A difference from the arrangement is a reason to inspect what happened. Ask whether the performance would teach a different text, make the right text harder to recall, or help the learner remember it. Preserve the difference even when the producer welcomes the result. Accepting a performance leaves the original arrangement and its permissions intact.

These are the producer's accounts of two keepers. Use them to develop the rubric. Their audio, timing and individual judgments still need labeling before listener evaluation.

- **Psalm 119, Resh.** A remix repeatedly echoed “Oh, Lord.” The producer replaced the first chorus's echo with an “ah-ah” on the same melody and kept the echo in the second chorus. The first chorus establishes that the phrase occurs once. The wordless part anticipates the later echo. Listen across both choruses before judging what a learner might repeat. An isolated clip of the second chorus loses the evidence that mattered.
- **Psalm 119, Mem.** Spontaneous gang vocals enriched a bubblegum pop performance. Check whether the backing part obscures the words or introduces a competing sequence. Unexpected voices alone did neither in this keeper.

### Questions for a targeted reviewer

| What was heard? | What matters to the producer? |
| --- | --- |
| A missing, added or garbled word | Would a learner acquire the wrong wording? Identify the phrase, the part carrying the text and any competing voices. A blind transcript can also be wrong. |
| An unusual pronunciation | Could it confuse a child or require a learner to mentally correct the word? Check the sung syllable even when the spelling matches. |
| A long instrumental break | Can a learner retrieve the next words without mentally replaying the break? A pause at a natural division of thought can help. |
| Quiet vocals | Distinguish a less enjoyable mix from one that makes the words hard to hear. |
| A sudden ending | Does it cut off a word, or does the abrupt resolution reinforce the passage's judgment? |
| A memorable hook or motif | Does it bring the next words to mind? Give a holistic judgment with a concrete reason. The producer finding the song stuck in their head the next day is separate evidence. |

The producer values immediate appeal, coherence and a distinctive identity across songs. A cooldown can serve the album as well as a crescendo. Avoid a genre quota or a default preference for pop. These examples supply context for judgment. They establish no numerical thresholds or weights.

## Directing attention

The location of a finding and the context required to judge it can be very different. Separate the question we ask, the evidence the reviewer can consult and the places a producer can audition afterward.

| Subject of attention | Useful context | Possible audition cues |
| --- | --- | --- |
| Is the consonant audible in “fulfillment”? | The surrounding phrase in the full mix, optionally supplemented by an isolated vocal | The transition between syllables |
| What might a learner repeat after hearing Resh? | Both choruses and their placement in the song | The wordless response in the first chorus and the echo in the second |
| Does a recurring motif help recall the next line? | The whole recording and arrangement | Several occurrences discovered during review, even when the original question had no timestamp |

A blind finding can direct the next listener to a phrase. Ask what is audible there without assuming an omission. Keep the rest of the recording available. Unknown timing is valid. Distinguish an inconclusive listen from a reviewer lacking the capability to investigate. Another listen may resolve the former, while the latter calls for a different capability.

## Review contract

The first blind pass receives audio and a neutral ID. The targeted reviewer receives the audio revision, approved arrangement, producer brief, active rubric, and any proposed region to inspect. For each finding return the criterion, audible evidence, approximate start and end when supported, uncertainty, and a suggested audition or repair. Attribute the evidence to the full mix or the isolated vocal. Keep the human answer key separate from both inputs.

The application can validate the shape of a finding and link it to playback. The producer supplies any eligibility thresholds, musical priorities and weighting. Save the rubric version on the review. An uncalibrated observation can still save audition time.
