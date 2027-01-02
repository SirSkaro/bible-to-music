# Bible Music · Ubiquitous language

These are the words the producer and the software use in the **Scripture music production** bounded context. They name decisions as well as things. For example, “repair this take” preserves its identity and creates a new audio revision. “Generate another take” requests another full performance and consumes a generation attempt.

Use [Conditional authority](conditional-authority.md) to check which actions a decision permits, what can block them and how to continue. For the assumptions behind a rule, look up its [domain owner and worked examples](../futures.md#f19-identify-and-test-domain-laws).

## Planning a passage

| Term | Meaning in this project |
| --- | --- |
| **Producer** | The person who directs the music, sets limits, provides listening expertise and chooses the keeper. |
| **Artist** | The role that proposes song boundaries and makes or carries out the musical choices delegated by the producer. |
| **Translation label** | The producer’s description of the supplied text, including an edition when relevant. The approved plan revision identifies the actual text and its word positions. |
| **Scripture range** | A contiguous span in a particular text. Endpoints can identify positions within a verse. The extent of the range is a value. |
| **Source passage** | The full Scripture range chosen for production. Titus can be the source passage. Titus 4 is an invalid range. |
| **Source endpoint** | The position after the final whole word of the source passage. It can fall inside a verse and still has to satisfy the song boundary policy. |
| **Song passage** | The contiguous part assigned to one song. It may equal the entire source passage. An arrangement identifies it by passage-plan identity, immutable plan revision and Scripture range. |
| **Song boundary** | The position immediately after a whole word at which a song ends. The next word starts the next song passage at an internal cut. |
| **Pinned boundary** | A single internal cut the producer has fixed. The artist may still suggest cuts before it, after it or between two pins. |
| **Proposed cut** | An additional boundary suggested by the artist. It ends a song in the preview. The producer can remove it, pin it or leave it open to replacement in the next proposal. |
| **Song boundary policy** | One choice of permitted endings, optionally intersected with a verse-end requirement. A verse end can fall in the middle of a sentence. |
| **Passage plan preview** | A proposed partition or the conflicts that prevent one. It distinguishes pins from proposed cuts and shows the words of each song or the available edits. It has no plan identity. |
| **Passage plan** · aggregate root | Owns a source passage, its boundary policy, pins and ordered song passages. Every revision has an approval that records the reference, translation label, supplied text, mapped words and each song passage’s ending facts. Approval requires exact coverage in source order and legal endings, including the fixed end of the source. Older approved revisions remain addressable. |

**In conversation.** “Let the artist divide Titus into song passages. Keep this cut fixed. Permit a semicolon only if it also ends the verse.” Both conditions apply at that cut. The same test applies when a producer draws every boundary by hand.

The producer pastes the numbered text through the end of the final verse. The workbench maps it to ordered verses before applying any selected source endpoint. The artist uses the approved word range and its saved mapping to link lyric placements to the song passage. [Production workflow](../workflows/production.md#supply-and-plan-the-source-passage)

## Directing and recording

| Term | Meaning in this project |
| --- | --- |
| **Producer brief** | The producer’s original directions and permissions for the artist. **Creative authority** identifies who decides structure, genre and prompt independently. **Creative latitude** is the breadth of acceptable exploration on an open choice. |
| **Fixed choices** · value object | The decisions every proposal must honor. The brief combines fixed directions with explicit `Genre:` and `Structure:` lines in a fixed prompt. For example, a producer can guide the genre toward folk and then fix Jazz in the prompt. The brief retains the guidance, and the treatment must use Jazz. |
| **Artist proposal** | The suggested structure, genre, prompt and placements. The producer’s saved words and permissions determine whether the proposal is valid. |
| **Treatment** | The chosen structure, genre and prompt together with the brief that authorized them. Every arrangement has a treatment, including a preview and the revision performed by a registered take. |
| **Arrangement approval** | The producer accepts an exact arrangement revision for one song passage. A later approval changes what the editor reopens. Each take keeps the revision it performed. |
| **Arrangement** · aggregate root | A versioned specification of the expected performance for one song passage. The arrangement checks that its lyric sequence follows the chosen structure and that the producer authorized any extra words. |
| **Lyric sequence** · value object | The song passage’s words and placements in performance order. First uses cover the song passage exactly once. Each lyric word keeps its placement and origin, even when two voices sing together. |
| **Lyric placement** | Words assigned to a musical section and voice, with their source span or authorized additional text. A **musical verse** is a section of the arrangement. A **Scripture verse** is an edition’s reference unit. |
| **Scripture origin** | A Scripture placement declares a first use, a repeat of an exact previously placed span, or an echo of a named earlier placement. A first use counts toward source coverage. |
| **Echo** | An intentional reuse of some or all of an earlier placement’s Scripture words. The arrangement links the echo to that placement. |
| **Overlapping vocal parts** | Two lyric placements in different voices arranged to sing in the same part of the performance. Their words stay in order within each voice. The arrangement declares the overlap independently of the echo. |
| **Chorus / refrain** | A musical role and its placement. A **repeated Scripture chorus** reuses the same declared span. A **single terminal chorus** occurs once at the end. A chorus echo continues a chorus without adding another occurrence. A **shared custom refrain** adds the exact words the producer authorized, once at the end of each participating song. |
| **Take** · aggregate root | One distinct full performance, linked to the arrangement revision it performed. A repair preserves the take, its arrangement revision and its earlier recordings. The producer can repair any existing audio revision of the take. |
| **Audio revision** · entity within a take | One immutable recording of that performance, with a revision identity and a checksum that verifies its bytes. An original recording has no repair history of its own. A repaired revision contains the complete edited performance. |
| **Repair** · value object | Identifies the parent audio revision of the same take, the positive duration measured on the resulting WAV and any join cues on that timeline. A repair can have no marked joins. |
| **Audio revision reference** · value object | The take identity and revision key together identify one exact audio revision. Listening, audition, and export select by this reference. A review keeps the reference to bind its evidence to that recording. |
| **Repair join** | An optional producer-supplied time on the repaired audio revision's timeline where edited audio meets the surrounding performance. The producer can audition the audio around the join. A listener finding comes from a separate review of the full mix. |

**In conversation.** “Use my prompt verbatim. Let the artist explore genres. Keep the chorus as written.” A wide creative latitude still leaves two of these decisions fixed. “This repair improved take two” identifies a new revision of the same performance.

## Listening and choosing

| Term | Meaning in this project |
| --- | --- |
| **Automatic blind review** | One requested local listen for each original from a particular generation request. Compare with the performed arrangement. Resumption continues the same request. A manual second opinion is independent. [Review identity](../decisions/0010-local-sqlite-persistence.md#automatic-review-identity) |
| **Listener observation** | What a listener reports hearing in the specified audio. A blind observation uses audio and a neutral identifier. Record the model or human source, audio revision, heard words and any word timings. |
| **Lyric word** | One word used to compare what the arrangement calls for with what the listener heard. For example, `Don’t` is one word and `give—thanks` is two. Each expected word keeps its placement. Words from the same Scripture position share that position. A custom refrain has no Scripture positions. [Comparison rules](../decisions/0013-offline-desktop-take-review.md#lyric-comparison) |
| **Word timing** · value object | A reported start and end in milliseconds together with the precision of those bounds. A listener can report a word without a timing. In that case its precision is also unknown. |
| **Finding** | A reviewable concern, its evidence and uncertainty. A lyric finding accounts for a located difference between the arrangement and the listener observation. It records each expected word's lyric placement and, for Scripture, its source position, identifies the heard words in the observation, and names the intended vocal part or possible parts where supported. Say whether the evidence came from the full mix or an isolated vocal. |
| **Omission** | An arranged word or phrase that the listener observation leaves out. |
| **Substitution** | Heard words in place of a different arranged word or phrase. |
| **Extra lyrics** | Words the listener heard at a point where the arrangement had no words. |
| **Unresolved lyric difference** | A located region where several equally plausible alignments disagree about which words match or which singer could have sung an observed word. The finding preserves the arranged and heard words, includes an audition window when supported, and makes the review inconclusive. |
| **Audition window** | The interval to play to check a finding. Specify its bounds and precision when supported. With unknown timing, the finding remains available for a whole-take audition. |
| **Blind screening** · derived value | What the current [built-in rubric](../listening-rubric.md#built-in-screening) can establish from one exact blind review. It preserves the observation and ordered findings, suggests what to investigate for each finding and leaves eligibility and scoring open. |
| **Criterion assessment** · value object | A question the rubric addresses, the judgment it supports and the reason. An inconclusive transcript comparison and an unassessed pronunciation have different meanings. Both leave the producer free to investigate. |
| **Producer rubric** | Producer-authored, versioned listening criteria. It distinguishes eligibility from ranking preferences. The offline workflow uses a whole-number score from 0 to 100 for eligible recordings, with higher scores ranking first. A rubric name and revision identify fixed criteria for assigning those scores. |
| **Take review** · aggregate root | An immutable assessment of one exact audio revision against the expected arrangement, with a required UTC creation timestamp. A blind lyric review records the listener observation and findings in performance order. A producer’s rubric review records a reason, eligibility and any ranking score under one rubric revision. It may cite the blind review of that recording. A new rubric review supersedes the earlier judgment for that audio revision and rubric in future comparisons. |
| **Finalist list** · aggregate root | The ranked eligible revisions for one song passage under one rubric revision. The list can contain fewer than the requested N. Its entries determine which revisions the producer can choose as keeper. |
| **Finalist** | A role earned by an eligible audio revision. Across all treatments, at most one revision from each distinct take may occupy a slot. |
| **Finalist entry** · value object | The exact audio revision, rubric review identity, score and reason that earned a place on one song passage's shortlist under one rubric revision. |
| **Keeper** | The role of the exact finalist revision the producer selected for export. Keep the producer’s choice even when it differs from the first-ranked recording. |
| **Keeper selection** · value object | The chosen finalist entry together with its saved shortlist. A new choice saves the list the producer auditioned. Keeper-only cleanup can replace an affected shortlist with a one-entry list that preserves the exact chosen revision and review. |
| **Song passage cleanup** | Removal of takes outside the producer’s retention choice for one song passage. The choice retains the keeper’s take or every take in the saved shortlist, together with their complete revision histories. |

**In conversation.** “The first three eligible takes were all in the same genre. I chose the second because I could hear every word. Its repair now ranks first. I can still export the original performance I chose.”

## Who made a performance

| Term | Meaning in this project |
| --- | --- |
| **Provider** | Who supplies a production capability. Mureka supplies generation. One provider might also supply an artist or a listener. Each role has its own responsibilities. |
| **Generator** | What performs an approved arrangement to produce full performances. A generator can run locally, as macOS speech does, or through a service. The artist proposes the arrangement. The generator performs it. |
| **Model** | The particular model requested for a task, such as O2 for generation through Mureka. A provider can offer several models. A model name alone cannot identify the provider. A speech engine can identify itself without claiming a model. |
| **Generator identity** · value object | A stable way to distinguish the generator used for a request, including its provider and the chosen model or local implementation as applicable. Renaming a menu item or rotating a key leaves this identity unchanged. |
| **Generation provenance** | How a generated take came into existence. Trace its original result to the run, operation and saved request, including the generator identity and approved arrangement revision. A repair adds to the recording history without changing who made the original. |
| **Preferred generator** | The producer’s current workspace choice for new work. Once admitted, a request keeps its own generator for recovery. |

**In conversation.** “I use Mureka now. This take came from macOS speech. If I resume the interrupted speech request, check the original operation.” The [request](../../src/bible_music/domain/generation_request.py) preserves the provider, engine and optional model. The [workspace preference](../roadmap.md#462-settings-and-credentials) and [current credential](../decisions/0022-provider-settings-and-credentials.md#provider-account-identity) can change independently.

## Running production

| Term | Meaning in this project |
| --- | --- |
| **Production objective** · aggregate root | What would count as success for one song passage. Each saved intention has its own identity. The latest is current. Saving it grants no authority to generate or review. An objective can exist before a run. |
| **Fixed batch** | An objective to commission a positive whole number of performances of one approved arrangement revision with one generator. It records whether to review the originals automatically. Count accepted performances even if a recording never arrives. |
| **Batch delegation** | The producer’s permission to commission a particular saved objective under the inspected input, performances per request, whole-request price ceiling and price basis. First admission records the delegation. Each subsequent request requires a fresh admission. |
| **Commissioned performance** | One full performance accepted under the delegation. A pair counts twice even if only one recording arrives. Unresolved requests hold choices. A manual purchase uses the same run independently. |
| **Batch intervention** | A producer’s instruction to pause, resume or permanently stop new admissions for one delegation. Affects future work only. [When each is available](conditional-authority.md#save-a-production-objective) |
| **Closed batch** | The producer stopped the delegation or the target has been commissioned. A stop is permanent. Completion depends on accepted choices alone. Both can be true if a final acceptance arrives after a stop. |
| **Batch authority** | Whether the producer permits another request and how many choices remain. Derive the remainder from the target less commissioned and held choices. The [run](../decisions/0002-replaceable-workflow-steps.md#intention-and-authority) can restrict it further. |
| **Production run** · aggregate root | One production with a spending cap, attempts per song passage and repairs per take. It grants funds and any required slots together. A run may pay for artist work before the first song passage exists. All generation in a run names one passage plan revision. |
| **Plan’s production run** | The run associated with a saved passage plan revision at first [generation admission](conditional-authority.md#generate-and-recover). It can already contain artist charges and holds. Speech and quoted generation use the same funds and attempts across arrangements. |
| **Exact USD** · value object | A nonnegative amount in whole billionths of a US dollar. One cent is 10,000,000 billionths. The same amount can appear in a cap, price, reservation or receipt. Its role and the evidence behind it determine what the producer can do. |
| **Run budget** | The producer’s spending authority in exact USD. Enter a new cap in whole cents on the desktop. A provider account balance is independent of the run budget. |
| **Run balance** · value object | The [financial position](../decisions/0002-replaceable-workflow-steps.md#run-balance) of a production run at one point in time. The cap, outstanding reservations, calculated expenditure and settled charges determine it. Each operation contributes once. |
| **Committed funds** | Spending plus outstanding reservations. Spending includes calculated expenditure and settled charges. The cap applies once across the whole run. |
| **Available funds and overrun** | Uncommitted budget is available for new work. Commitments above the cap are an overrun. At the cap both are zero. A debit above an estimate can use up spare funds without causing an overrun. |
| **Paid operation** · entity within a run | A potentially billable action identified within its run. The same identity survives submission, timeout, restart and settlement. The provider may also assign a job ID. |
| **Request price** · value object | The amount to reserve for the whole operation and its basis. A **maximum** bounds the charge. An **estimate** guides authorization when the supplier can charge a different amount. Include every choice and any required reads. |
| **Generation quote** · value object | The exact prepared request, song passage, performance count and request price. The producer inspects those terms before authorizing the request. Changing even one billionth or only the price basis requires fresh consent. A quote alone holds no money or slots. |
| **Cost reservation** | The full request price held before submission. An unknown price prevents admission. A timeout keeps the reservation outstanding. |
| **Quoted submission** | Only a fresh reservation for the exact admitted quote permits a send or a [local refusal](../decisions/0023-generation-authority-and-evidence.md#local-refusal-and-provider-rejection). Beginning submission consumes permission to send. Hold the price and every requested attempt until the outcome is known. A missing reply leaves acceptance uncertain. [Resume](../decisions/0002-replaceable-workflow-steps.md#generation-recovery) can check the original operation but cannot submit it again. |
| **Acceptance** | Evidence that the provider accepted the work. Held slots become used even if the job later fails. A job ID can first arrive after settlement. Once known, it stays with the operation. A job can be accepted before any result is ready. |
| **Calculated expenditure** | Count the full admitted price once at acceptance, even if fewer recordings arrive or the job fails. The work can finish without a receipt. |
| **Settlement** | Independent confirmation of the actual charge for this operation. Replace its calculation with the confirmed debit. A smaller debit restores the difference. A higher debit against an estimate reduces the remaining budget. A zero charge still counts the accepted work. |
| **Disputed receipt** | A reported amount above the promised maximum or different from an established debit. For the [same identified job](../decisions/0023-generation-authority-and-evidence.md#conflicting-evidence), keep the first such amount visible. Exclude it from spending and continue retrieving verified results. An estimate alone cannot establish a dispute. |
| **Rejection** | Confirmation that the provider did no work and charged nothing. Release funds and slots together. |
| **Reconciliation** | Resolve an outstanding reservation using evidence for the original operation. A repeated settlement cannot spend the money twice. |
| **Generation request** · value object | The exact input prepared for one approved arrangement revision. It records the generator identity, rendered lyrics, effective generation settings, any lead vocal preference and any prompt to send. Inspecting the proposed input and performance count spends no attempts. Once admitted, the run and operation identify the submission and its song passage. The approved treatment retains its prompt even when the generator takes lyrics alone. Preparation and reservation provide no evidence of provider acceptance. |
| **Generation report** · value object | What the generator has established about the original operation. It can supply accounting evidence and a final set of result identities or a reason for permanent delivery loss. An empty final set confirms that the job produced no usable results. An absent set leaves the number of results unknown. |
| **Generation progress** · value object | The saved request, its operation and the status of each identified recording. Each result identifies at most one distinct take. A permanent loss requires a reason. Work is outstanding while acceptance is uncertain, accepted work awaits a final report, or any recording still needs retrieval. |
| **Permanent delivery loss** | The generator confirms that delivery can no longer succeed. Before results are identified, close delivery without asserting how many existed. After identification, retire only pending recordings. Preserve the attempt, spending evidence and saved takes. |
| **Retrieval** | Obtain one identified result and register its original recording. A temporary interruption leaves that result pending. A permanently unavailable recording has an explanation. Deleting a take retires its result so recovery cannot restore it. |
| **Generated performance** · value object | One available original recording and the stable result identity supplied by the generator for that operation. The run, operation and result together identify one registration. Reprocessing that result preserves the existing take and all its revisions. Different results may have identical audio. |
| **Generation attempt** | One requested full performance for a song passage. A request for two full performances needs two slots. An accepted attempt can yield no usable take. A free spoken performance also uses one attempt. |
| **Repair allowance** | A bound on repair iterations for one take across its audio revisions in the run. A region regeneration uses this allowance and any applicable budget. A fresh full performance uses another generation attempt. |
| **Recording usage** | The total encoded bytes of the workspace's stored audio revisions, including original recordings and repairs. A saved passage plan shows the usage attributable to its exact plan revision. |
| **Deletion impact** | The records affected by deleting a take or an exact passage plan revision. It identifies arrangements kept for surviving takes and totals the encoded recording bytes to remove. Plan deletion requires the same impact the producer confirmed, including the exact record identities. Outstanding generation protects its plan even when the impact is unchanged. |
| **Workspace recording limit** · value object | An optional byte threshold for starting a new take. With a limit set, usage must be strictly below it at admission. A take admitted below the limit may finish above it. |

**In conversation.** “The provider accepted two performances, then both failed. Count both attempts and the full price. If we get a receipt, use the actual debit.” [Worked example](../workflows/production.md#reserve-work-and-reconcile-charges)

The aggregate boundaries are a starting model for the producer’s invariants. The editable drawing shows structural references between them. Workflow branches live separately. [Editable domain model](domain-model.drawio) · [Production workflow](../workflows/production.md) · [Eric Evans, Domain-Driven Design Reference, mirrored copy](https://studylib.net/doc/26315235/ddd-reference-2015-03)
