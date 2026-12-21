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

## Generation controls

[Cycle 4](roadmap.md#46-mureka) starts with a small set of choices. The producer has used Mureka O2 because other models tended toward gospel regardless of the intended genre. Preserve the freedom to pair the same artist with a different generator, such as Suno or a local engine.

Introduce controls when the producer has a decision to make. Which choices should the producer fix, guide or delegate to the artist? Which belong to a particular generator? Revisit model selection, batch size, vocal direction and reference material with examples where they affect memorization, creative control or cost. Show the effect of any batch-size change on both spending and attempts.

The current treatment includes approved text. A generator might work from lyrics alone, or accept an audio reference. Before changing the treatment, establish what the producer approves, what the artist may change, how to preserve the reference across restart and how to handle a generator that cannot honor it.

## Provider identity and production history

[Cycle 4.6.2](roadmap.md#462-settings-and-credentials) starts with a generator identity on the saved request, a workspace preference and a shared credential per provider. Use the following examples to revisit [ADR 0022](decisions/0022-provider-settings-and-credentials.md) and the [domain model](domain/domain-model.drawio) as the producer’s needs and the available evidence change.

| When this happens | Decision to revisit |
| --- | --- |
| An operation or charge depends on which account performed the work | Can we establish [account identity](mureka-api-contract.md#settings-and-account-identity) across key rotation? The [offline examples](roadmap.md#465-submission-and-recovery) bind a provider-scoped account. Confirm the identifier’s stability and access to historical jobs before relying on it live. Revisit multiple accounts or workspace-specific access when a producer actually needs different accounts. |
| The producer needs to discover or compare capabilities across installed generators | Consider a provider catalog. Keep installation details in application wiring. Identify any production rules that depend on the catalog before moving those concepts into the domain. |
| Enrolling, suspending or retiring a provider becomes a business decision with rules that must change together | Consider a provider aggregate. First identify the decision it owns and how historical references survive retirement. |
| An artist and listener use the same provider, or the same model is offered by different services | Compare how each role identifies its work. Share identity values where equality means the same thing. Preserve separate artist, generator and listener contracts. |
| A producer needs to control a model, batch size or other provider-specific choice | Revisit [generation controls](#generation-controls) and capture the effective choice on the request. Distinguish what was requested from what the service can confirm. |
| A producer wants to trace a keeper through generation and repairs | Try the existing **Arrangement** view first. Consider a dedicated history view if it cannot explain the original performance, subsequent edits and supporting reviews. |
| Enough comparable work exists to ask which generator yields more keepers | Compare cost, attempts and keeper rates by provider and model on comparable passages and briefs. Separate generation quality from differences in listener, rubric and selection. |

## Settings for several models

For the [first fal experiment](roadmap.md#466-live-verification), preselect Mureka O2. Show the producer which provider and model will perform the arrangement. Keep the credential with fal and the generator preference with the workspace. Leave model selection and price editing out of this slice.

Revisit Settings when a producer wants to compare two supported models through one provider. Can the installed generators already express the choice? If availability varies by account or changes independently of releases, consider a narrow outbound port owned by `app/settings`. Ask which models this provider can offer **for the selected task**. Let the adapter discover them and offer only choices the workbench can actually use. A model disappearing should explain why new work is unavailable. It cannot silently redirect an approved request or change how an old one resumes.

Revisit editable rates if maintaining an adapter's built-in prices becomes a recurring problem. A producer changing a price assumption, correcting a recorded expense and [changing a run's budget](roadmap.md#3-production-runs-and-limits) are three separate decisions.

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

## Measure the work saved and the keepers missed

In 2026 the producer generated more than 730 performances, about a day and a half of music, and kept roughly 32. That history gives a reason to measure both the cost of producing candidates and the time spent finding keepers. It does not establish a target ratio or explain why individual performances were passed over.

Compare candidate generation and review separately. For the same song passages, how many attempts and how much spend lead to a keeper? For the same recordings, how much audition time does a shortlist save and how often does it retain a known keeper? Include unconventional successes like [2 Peter 2:1–3](creative-principles.md#an-unexpected-keeper) when looking for blind spots. A faster review that screens out the producer’s best surprises has a real cost. [Listener evaluation procedure](workflows/listener-evaluation.md)
