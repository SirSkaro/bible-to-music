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
