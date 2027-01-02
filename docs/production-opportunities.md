# Longer-term production opportunities

These are questions to revisit as the producer uses the workbench. The [feature roadmap](roadmap.md) gives the build order. The [futures roadmap](futures.md) records design work on existing behavior. Use the [creative priorities](creative-principles.md#creative-priorities) to judge whether an opportunity is worth pursuing.

## More precise producer direction

**Pinned range.** A producer might want “Make verses 6–10 one song and divide the rest as you see fit.” Pinning the ends of verses 5 and 10 still permits a cut after verse 8. A pinned range would fix the exact span and rule out internal cuts. Its ending and any preceding internal cut would still have to be legal. A [cycle 2 pin](roadmap.md#producer-control) fixes a single cut. Never infer a protected range from adjacent pins.

**Length guidance.** A producer might ask for about six songs, roughly two to three minutes per song or a range of word counts. Explore which choice actually helps with memorization. Ask what should happen when a preferred length would split a thought or conflict with a pin. The structure, repetitions, tempo and delivery all affect duration. Compare estimates with finished recordings before offering a duration prediction.

## Alternative artists

Keep the [offline boundary strategy](decisions/0021-replaceable-artist-strategies.md) available for quick, private, repeatable work without a provider. Compare alternatives on the same selected words, pins and eligible positions.

| Approach | Question for the producer |
| --- | --- |
| Paragraph or discourse divisions | Do divisions present in the supplied text follow the author’s argument? Which formatting survives the paste and word mapping? |
| Sentence and word-count heuristics | Where does a cheap, repeatable choice separate ideas that belong together? |
| Grammatical or semantic analysis | Can it keep a question with its answer or a conclusion with its grounds when punctuation alone misses the connection? |
| Language model or a combination of strategies | Does interpreting the passage in context improve the divisions enough to justify the extra time, cost and review? |

Keep examples where several divisions work. Record which cuts the producer kept, moved or removed and why. Compare the time to reach approval and the amount of intervention alongside the producer’s assessment of cohesion. A strategy that earns approval quickly still needs to respect every fixed choice. Introduce [billable operation safeguards](roadmap.md#3-production-runs-and-limits) before any paid proposal.

## Stacking production strategies

Try a cheap rule first. For example, several well-supported omissions across different lines might justify recommending another performance. Let the rule abstain when the evidence is ambiguous or a strong performance might merit a repair. Only then ask a reasoning model to weigh the alternatives, if authorized. Preserve which strategy decided, its evidence and why it deferred. An unavailable model should leave the decision open.

Compare this combination with each strategy alone on the same recordings. Count model calls avoided, cost, time and promising takes missed in producer spot checks. Apply the same [authority and stopping rules](#when-autonomous-production-should-pause) to the whole sequence. A handoff grants no new permissions or retries.

## When autonomous production should pause

Before automating retries in [cycle 5](roadmap.md#5-automated-production-and-review), ask what forces a sequence of decisions to end. A strategy might use a simple rule about omissions across several lines or ask a model to weigh repair against another performance. Exercise both against the same authority and stopping rules. A recommendation to regenerate cannot authorize a purchase.

Try a provider that always rejects before acceptance, a free listener repeatedly returning inconclusive evidence and an artist alternating between two previously tried treatments. Each step can be legal and leave the song no closer to a keeper. A new proposal ID alone is poor evidence of progress.

Explore a **ranking function** for termination. For each uninterrupted sequence of autonomous decisions, can we identify a nonnegative integer that strictly decreases on each step? One candidate is a finite allowance for decisions before the producer must intervene. A narrower allowance for retries without progress needs a precise definition of progress and a bound on how often progress can reset the allowance. Compare both with stopping immediately when the same unresolved decision recurs.

Reopen just before the bound and check that restarting grants no extra work. A pause should explain the obstacle and preserve the strongest candidates. Keep recovery of existing purchases available. Waiting for a provider or the producer can take indefinitely long, so distinguish a bound on new decisions from a guarantee of delivery.

## Producing songs in sequence

The producer has tried generating an entire passage before repairing any song and working through one song at a time, including repairs. Prefer the latter when a song has a particular role in the album. Finding the right treatment can take weeks. Discovering that every take failed while still working on that song makes the difficulty visible early.

For [production objectives](roadmap.md#52-production-objectives), start with a shared run budget and per-song attempt limits. At a steady price these indirectly constrain generation expenditure. They leave separate costs such as listening and repair, and guarantee no funds for later songs. Revisit a per-objective spending limit if one difficult song regularly consumes funds the producer meant to use elsewhere. Distinguish limiting what one song can spend from reserving funds for the next.

Before automating passage order, try a song with one promising take awaiting repair and several poor alternatives. Ask when to advance, when to wait for the producer and how to make a deliberate deferral visible. A preference for sequential work still leaves room for several treatments of the current song and recovery of outstanding work on other songs.

## Generation controls

[Cycle 4](roadmap.md#46-mureka) starts with a small set of choices. The producer has used Mureka O2 because other models tended toward gospel regardless of the intended genre. Preserve the freedom to pair the same artist with a different generator, such as Suno or a local engine.

Introduce controls when the producer has a decision to make. Which choices should the producer fix, guide or delegate to the artist? Which belong to a particular generator? Revisit model selection, batch size, vocal direction and reference material with examples where they affect memorization, creative control or cost. Show the effect of any batch-size change on both spending and attempts.

The current treatment includes approved text. A generator might work from lyrics alone, or accept an audio reference. Before changing the treatment, establish what the producer approves, what the artist may change, how to preserve the reference across restart and how to handle a generator that cannot honor it.

## Provider identity and production history

[Cycle 4.6.2](roadmap.md#462-settings-and-credentials) starts with a generator identity on the saved request, a workspace preference and a shared credential per provider. Use the following examples to revisit [ADR 0022](decisions/0022-provider-settings-and-credentials.md) and the [domain model](domain/domain-model.drawio) as the producer’s needs and the available evidence change.

| When this happens | Decision to revisit |
| --- | --- |
| A producer needs to choose a wallet or attribute purchases across accounts | Revisit account identity only when that decision becomes necessary. See [recovery after a credential change](#recovery-after-a-credential-change). |
| The producer needs to discover or compare capabilities across installed generators | Consider a provider catalog. Keep installation details in application wiring. Identify any production rules that depend on the catalog before moving those concepts into the domain. |
| Enrolling, suspending or retiring a provider becomes a business decision with rules that must change together | Consider a provider aggregate. First identify the decision it owns and how historical references survive retirement. |
| An artist and listener use the same provider, or the same model is offered by different services | Compare how each role identifies its work. Share identity values where equality means the same thing. Preserve separate artist, generator and listener contracts. |
| A producer needs to control a model, batch size or other provider-specific choice | Revisit [generation controls](#generation-controls) and capture the effective choice on the request. Distinguish what was requested from what the service can confirm. |
| A producer wants to trace a keeper through generation and repairs | Try the existing **Arrangement** view first. Consider a dedicated history view if it cannot explain the original performance, subsequent edits and supporting reviews. |
| Enough comparable work exists to ask which generator yields more keepers | Compare cost, attempts and keeper rates by provider and model on comparable passages and briefs. Separate generation quality from differences in listener, rubric and selection. |

## Settings for several models

For the [first live experiments](roadmap.md#466-live-verification), preselect Mureka O2. Show the producer which provider and model will perform the arrangement. Keep a global credential per provider and the generator preference with the workspace. Leave model selection and price editing out of this slice.

**What would it take to use tomorrow's model without a release?** Try a successor to O2 using the same request and result contracts, then a model from another family with different controls. Can the installed generators already express the choice? Revisit discovery when availability varies by account, changes independently of releases or the producer needs to compare options.

| Producer question | Responsibility to keep separate |
| --- | --- |
| Which models can I use for a song through this provider? | Consider a narrow catalog port owned by `app/settings`. Offer the intersection of provider availability and capabilities the workbench can actually exercise. A listing alone proves little about trial access, pricing, recovery or downloadable originals. |
| What can I direct on this model? | Describe meaningful choices for this route, such as a vocal preference, vocal reference, performance count and recording format. Reuse controls where the choices mean the same thing. Try a specialized editor when they differ. Keep vendor field names and wire schemas out of application policy. |
| Can it perform **this** arrangement? | [Request preparation](../src/bible_music/app/generation/ports/outbound.py) still checks actual rendered lengths, placements, fixed directions and combinations of inputs offline. Show conflicts before authorization. A supported field in a catalog cannot answer this question. |
| What am I authorizing? | Resolve the selection to one concrete generator, model, prepared input, count and price before admission. If the producer delegates model choice, make the permitted choices explicit. Record any confirmed execution details separately. A disappeared model cannot silently redirect an inspected request or change how an old one resumes. |

Try adding a model through data alone when an installed adapter already understands the entire exchange, including billing and recovery. A new interaction or a different meaning for an existing field can warrant code. Share [O2 section rendering](wavespeed-o2-research.md#where-the-architecture-holds) only where the rules match. Avoid making one provider's preparation the template for every model.

**Leaving the singer open is a creative choice.** A producer or artist can deliberately leave a supported preference unset to give the model latitude. A route can also lack the control entirely. Both can omit `lead_vocal` on the [prepared request](../src/bible_music/domain/generation_request.py). Explain the difference in inspection when it matters. An artist choosing a preference should keep it coherent with the approved prompt. A prompt can already suggest a singer and the model may ignore a separate preference. Preserve fixed text verbatim, keep arranged voice assignments distinct and surface an unsupported requirement. An absent field cannot tell us which voice actually sang.

Revisit editable rates if maintaining an adapter's built-in prices becomes a recurring problem. A producer changing a price assumption, correcting a recorded expense and [changing a run's budget](roadmap.md#3-production-runs-and-limits) are three separate decisions.

## Recovery after a credential change

**Producer guidance.** Avoid switching provider accounts while a passage has work in flight. Replacing the key affects every workspace using that provider under this OS user. A submission could charge the newly selected account, and earlier recordings or receipts may become inaccessible online. Finish pending downloads first when possible. Saved recordings remain available locally.

The [decision for 4.6.6d.3](decisions/0022-provider-settings-and-credentials.md#provider-account-identity) assumes a trusted individual or family. The production run limits spending and attempts. The workspace limits stored recordings. These limits do not isolate family members or manage access to external wallets. Keep the provider responsible for deciding whether a key can read a purchase.

Use the saved generator and job with current access. Keep conflicting or unavailable evidence unresolved. Only revisit account tracking for a concrete purchasing or attribution decision. A provider that reuses job numbers may require a more precise purchase reference in its adapter.

## Reconcile a production run

**Producer question.** “I have the recordings. How much of this run's expenditure can the provider confirm, and what still needs attention?” Try an explicit online **Reconcile** action for one run. Start with a comparison the producer can inspect. Show when it was checked, how much was covered and which operations remain unresolved. A partial check must be visibly partial, even if the totals happen to agree.

| Example for the offline demonstration | Evidence and effect |
| --- | --- |
| A saved song still carries a $0.070 calculation. The final charge is $0.063425. | Show the $0.006575 difference. Once applied, the receipt replaces the calculation exactly once. Preserve the inspected price and basis. Show how available funds changed. |
| An accepted song fails after a $0.070 debit. A separate $0.070 refund arrives later. | Show both events. Once final, settle at zero. The attempt remains used and there is no take. A rejection before work and cost would have released the slot. |
| A deduction is visible but provisional, a page is missing, or no matching record has appeared. | Indicate pending or incomplete evidence. Keep calculated spend. An empty search cannot confirm a free song. |
| A key can retrieve a song but lacks billing permission, or the provider cannot identify this purchase. | Explain which operation could not be checked. Continue with independent operations. Leave playback, delivery and existing holds alone. Never infer a match from lyrics, timing or a wallet delta. |
| The same receipt appears twice, or two checks race. | Replaying identical evidence has no additional effect. A conflicting amount, a refund after final settlement or an unexpected job needs investigation. Preserve the earlier evidence. |
| A final debit exceeds an estimate. | Record the full debit, show any overrun and preserve other holds. A debit above a promised maximum conflicts with the [ledger contract](decisions/0002-replaceable-workflow-steps.md#offline-accounting-contract). Surface that conflict explicitly. |

[Generation recovery](decisions/0023-generation-authority-and-evidence.md#conflicting-evidence) now preserves the first disputed amount per operation. It can outlive the plan. Treat it as a lead for investigation. A later valid receipt can settle the operation while that earlier discrepancy remains visible. Revisit whether the producer needs a history of receipts and a decision about how to acknowledge or resolve a discrepancy here.

**Keep the first comparison small.** Start with accepted operations with a saved provider job. Show the original operation, provider, model, price and basis, current calculation or settlement, matched deductions, refunds, net charge, difference and evidence status. Keep unidentifiable operations in the report. A lost submission reply remains a separate recovery problem. A wallet top-up, promotional funding, another workspace's charges and unrelated use of the account do not settle this run.

**Where the work belongs.** Give the application a billing lookup port that can read evidence for a specific purchase. It needs no submission, polling for music or recording download capability. Verify access and any cost of the check before offering it. In the adapter, follow all pages, preserve exact amounts, match provider event identities and reject contradictory duplicates. For [WaveSpeed](wavespeed-o2-research.md#what-the-producer-can-know-about-cost), filter by prediction UUID and pair deductions and refunds by order. Check posting delays and what proves finality. For [fal](generation-provider-comparison.md#what-fal-would-have-to-prove), investigate request-scoped events and the extra permissions they require. Keep credentials and unrelated transactions out of evidence.

**Separate comparison from correction.** An inspection leaves the ledger alone. For a later apply action, recheck current operation state and use [settlement](../src/bible_music/app/production_runs/runs.py) for a proven final net charge. Decide what event references and observation times must survive restart for an audit. Today's settlement is final. If corrections after settlement become necessary, design a traceable adjustment with a reason and its own duplicate protection before changing that rule. Keep manual corrections and changes in budget authority separate. Delayed receipts alone never require **Resume**, lock a passage or prevent local audition. Use sanitized offline exchanges to demonstrate these outcomes without paying for a failure.

## Several services through one provider

An aggregator could let the producer configure one credential for music generation, listening and cover artwork. Treat this as a convenience when [comparing providers](roadmap.md#466a-compare-providers-and-models). Check which models are actually available for each role and what happens to outstanding work if one disappears. A common account still needs separate spending decisions for each paid action. Keep the [blind listener's inputs](workflows/listener-evaluation.md) limited to a neutral identifier and the exact audio even when the same service generated it.

Explore assembling an album from finalists across song passages and creating cover art for the selected sequence. Preserve the producer's choice of keeper and exact revision for each exported song. Revisit [album direction](#album-direction) when grouping, ordering or artwork needs its own approval.

## Conversational production and reactive updates

Try an assistant inside the desktop workspace. Start with a question that would otherwise require inspecting several songs, such as “Which songs have no attempts left and fewer than three eligible finalists?” Then consider “Try two quieter performances of this song for at most $5.” Clarify which creative decisions can change and what the producer has authorized before spending anything.

A local tool can call an application port directly. Consider an MCP driving adapter if a second client or agent runtime needs the same tools. Both chat and conventional controls must honor the same approvals, budgets, attempt limits, deletion confirmations and [recovery rules](roadmap.md#45-when-an-action-is-allowed). A lost reply never authorizes a fresh submission. Decide which actions require an explicit confirmation in the owning window.

If chat can change what the producer sees, try **application-owned change notifications**. For example, once a generation reservation commits, notify interested presenters of the affected run and song. They can reissue existing queries to refresh attempts, budget and progress. Registration could also refresh recording usage and the take list. Preserve any unsaved edits. Keep Qt, thread dispatch and reactive library types in the adapter.

Start in process if the desktop hosts both callers. Publish only after commit. A missing subscriber or failed refresh must leave a successful operation successful. Reopening or refreshing must recover current state from storage. Keep durable recovery independent of notification delivery. A separate process would need a way to observe changes across that boundary. Wait for a concrete consumer before choosing a transport.

## Portable offline speech

The [macOS speech adapter](../src/bible_music/generation_adapter/speech.py) proved that an approved arrangement can become an audible take, survive restart and reach review. Keep it for now. Before distributing the workbench on other operating systems, evaluate a cross-platform offline speech engine behind the same [generation ports](../src/bible_music/app/generation/ports/outbound.py).

Try a clean installation on each target platform. How much do the engine and voice data add to the download? Can we redistribute both and generate a take without network access? Check that the producer can reopen and audition the saved take on a machine without the original voice. If synthesis is interrupted, establish what evidence survives and whether the original recording can be recovered without starting another performance. [Current recovery limits](workflows/production.md#resume-generation)

## Recording quality and surgical repair

The producer usually downloads the WAV for a keeper that needs no repair or was fixed by region regeneration. A manual repair calls for both the WAV and separated stems. In the producer’s experience, recombining the stems can change the sound elsewhere in the song.

Preserve the full mix outside the defect. Cut out only the affected interval, insert the matching interval from each stem and correct the vocal there. Save the complete edited mix as a child audio revision of the same take. Audition both joins and review the whole new mix. Keep the original available for comparison.

If [remote separation](generation-provider-comparison.md#other-work-costs-money-too) needs a compressed upload, try encoding the exact revision's WAV in memory with a fixed encoder version and settings. Verify repeatability and check the returned stems for timing shifts at both joins. Keep the lossless mix as the editing source. The temporary upload is neither a new revision nor a replacement original.

If a provider offers cheaper previews, can the producer audition one locally, then obtain the exact full-quality performance after selection? What evidence carries across recordings with different bytes or timing? Resolve this before letting a later download inherit a review or keeper selection. Account for any paid separation or retrieval explicitly. [Generation questions](roadmap.md#46-mureka) · [Automated production and review](roadmap.md#5-automated-production-and-review)

## Album direction

The producer made **one album per chapter of 1 Peter**. A single source passage could therefore supply several albums. The passage plan answers which words belong to each song. Album direction asks how a group of songs sounds together. The relationship between those decisions is still open.

Try a sequence with a build, a peak and a quieter transition. Give the artist the movement of the text, the neighboring songs’ treatments and the producer’s fixed choices. Ask whether a change in energy helps the listener follow the argument and distinguish the songs. Let the text interrupt the arc. Variety across songs gives no reason to impose a genre quota on finalists for one song.

Before introducing an album aggregate, find a decision that must hold across songs in a single change. Would the producer want to regroup songs without revising their Scripture ranges? Would a new treatment for one song require another approval of the sequence? Until the answers establish a shared invariant, keep per-song creative authority and passage plan identity intact.

## Runtime artist skills

Future AI artists could use the [creative principles](creative-principles.md) as a shared foundation for role-specific instructions.

| Role | Judgment to teach |
| --- | --- |
| Song boundary artist | Read the entire selection and preserve a train of thought within the legal cuts. |
| Album direction | Give songs identities that aid recall and hear them in sequence. |
| Arrangement artist | Work within the brief, adapt form to the passage and draw out implications supported by the words. |

These instructions would ship with the artist that uses them. The repository’s engineering skills guide development separately. When comparing artists, retain the relevant instruction and model versions with the evaluation. Use teaching examples distinct from held-out judgments. Preserve the [blind listener’s inputs](workflows/listener-evaluation.md) even if an artist can explain every musical choice.

## Adopting a rubric for a passage

[5.3.1](roadmap.md#5355-screening-decisions-and-execution) uses one [built-in screening rubric](listening-rubric.md#built-in-screening). When producers need to adapt it, let a passage adopt a fixed revision. Several passages may share it. Revising the starting rubric leaves earlier adoptions, outstanding assessments and saved keepers intact. Give producers a deliberate way to adopt a successor without making them manage version numbers. Reassess from adequate evidence where possible. Changing a standard grants no authority to pay for another listen.

**When to offer several starting rubrics.** Look for the producer repeatedly making the same changes for the same kinds of passages. Try reusing an existing named revision as a starting point before introducing a separate template lifecycle. A library earns its place when choosing among those standards saves work. First check whether the same standard already works with a different brief.

**The duration example.** The producer welcomed a three-and-a-half-minute song in 2 Peter. Similar lengths across Psalm 119's twenty-two stanzas add up quickly. Ask which decision would actually change.

| Question | Where to explore it |
| --- | --- |
| Does the pacing help a learner retrieve the next phrase? | A rubric criterion applicable to both passages |
| Should the artist favor concise treatments for these stanzas? | A passage brief that can also inform the reviewer |
| Can a longer song fit because the other songs are short? | [Album direction](#album-direction), if a decision ever depends on the other recordings. The producer has set no hard duration cap. |

Write a judgment as **J = f(E, R, C)** to identify the evidence, rubric revision and applicable production context needed to interpret it. Hold two fixed and vary the third to learn what influences a review. Retain reviewer provenance separately. Repeated model judgments can differ even with identical inputs.

## How much should a reviewer decide?

**The producer can independently delegate assessment, exclusion from the shortlist and action on an assessment.** A reviewer can identify a problem without permission to exclude a revision. Exclusion grants no authority to delete a recording, order a repair or buy another performance. Keep attributable evidence available for spot checks and later decisions. [Screening and retention](creative-principles.md#screening-and-retention)

Use the [producer's examples](listening-rubric.md#what-would-someone-learn-to-sing) to test these distinctions. Introduce new representations when a decision needs them. One listener response might contain both an observation and an interpretation.

| Question | Dimensions to preserve or revisit | Trigger for a separate decision |
| --- | --- | --- |
| Observation · What did someone hear? | Exact audio, listener, full mix or isolated vocal, phrase, timing precision and requested scope | A second opinion or a new rubric needs the same evidence. Check coverage before paying to listen again. Silence about an unrequested criterion leaves it open. |
| Finding · How does it compare to the arrangement? | Expected placement, heard words, voice, overlap, possible interpretations | “He did sing that word” disputes a finding. Preserve the original report when recording the correction. |
| Judgment · What does that mean under one criterion? | Effect on accurate recall, musical context, reason, uncertainty, required or preferred qualities | “I hear that pronunciation and accept it” challenges the interpretation. Add a scale or categories when a producer decision uses the distinction. |
| Assessment · How does this exact revision fare overall? | Eligibility, holistic merit, unassessed criteria and evidence of exceptional qualities | An ineligible recording with a superb hook may warrant repair. Preserve the reason even when it cannot receive a finalist score. |
| Production decision · What should happen next? | Repair feasibility, effort, alternative takes, objective and authority | “He missed it, but save this one for repair” accepts the defect. Trimming an extra sound and supplying a missing word may need very different tools. Revisit in 5.4 and 5.7. |

### When several listeners disagree

Try [stacking strategies](#stacking-production-strategies) or independent specialists when a single listener repeatedly misses a known defect or sends too many clean takes for audition. Compare sequential checks with parallel listening on the same recordings. Parallel work can reduce elapsed time while spending money a decisive early result could have saved. Keep the blind listener's inputs neutral. Give a targeted listener enough context to compare distant choruses. Measure the value of that context on held-out recordings.

| Signal | Experiment worth trying |
| --- | --- |
| A missing judgment and opposing judgments need different follow-up | Track support and counterevidence separately. Belnap's four possibilities are neither, support only, opposition only and both. Try a focused second opinion for conflict. A transcript's silence alone may be insufficient evidence of absence. |
| A gradual quality repeatedly gets forced into arbitrary buckets | Explore [fuzzy membership](https://plato.stanford.edu/entries/logic-fuzzy/) for qualities such as a disruptive break in context. Keep degree, listener confidence and disagreement separate. A halfway rating cannot distinguish two moderate judgments from two opposing extremes. |
| A single total hides different exceptional performances | Inspect the Pareto frontier across comparable dimensions. Check whether the added choices improve the shortlist enough to justify the audition time. |
| One reviewer systematically crowds out another's candidates | Compare producer and machine scores on the same revisions under one rubric. Start with a shared scale and visible authorship. Revisit calibration if the effect changes which performances reach the producer. |

## Measure the work saved and the keepers missed

In 2026 the producer generated more than 730 performances, about a day and a half of music, and kept roughly 32. That history gives a reason to measure both the cost of producing candidates and the time spent finding keepers. It does not establish a target ratio or explain why individual performances were passed over.

Compare candidate generation and review separately. For the same song passages, how many attempts and how much spend lead to a keeper? For the same recordings, how much audition time does a shortlist save and how often does it retain a known keeper? Include unconventional successes like [2 Peter 2:1–3](creative-principles.md#an-unexpected-keeper) when looking for blind spots. A faster review that screens out the producer’s best surprises has a real cost. [Listener evaluation procedure](workflows/listener-evaluation.md)
