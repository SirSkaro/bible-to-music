# ADR 0004 · Song passages, creative authority and finalist selection

**Decision.** Use the producer's terms *source passage* and *song passage*. A song passage can equal its source. Boundaries between them are edition-specific word positions. A complete plan covers the selected source exactly once in order. Manual, pinned and delegated cuts all use the same validator.

**Scripture input.** The producer types a translation label and pastes the numbered text through the end of the last verse. The application’s `ScriptureLookup` resolves the reference to ordered verses from the shared offline index. The domain’s `ScriptureParsingStrategy` maps a paste to one body per expected verse. The greedy strategy accepts verse-numbered blocks and takes the next matching marker. Word positions and song boundary validation apply to the resulting verse bodies. Each approved revision saves the translation, paste, mapped words and partition for later arrangement and review. [Production workflow](../workflows/production.md#supply-and-plan-the-source-passage)

**Reason.** The reference index changes when the supported versification changes. The parsing strategy changes when producers bring a different paste format. The passage plan changes when the producer can end songs in new places. A new paste format can satisfy the domain’s parsing protocol and reuse the word mapping, ending policy and storage contract through the same use cases.

**Ending policy.** Choose sentence endings, sentence endings or semicolons, or any whole word. Intersect that choice with the optional verse-end requirement. A period in an abbreviation is insufficient evidence of a sentence end. Closing quotation marks can follow the terminal punctuation. Validate the fixed end of the source as well as each internal cut. Keep display and normalized word offsets traceable to the original edition. Distinguish headings, verse numbers and footnotes from sung text. Compute eligible positions before asking the artist to propose a plan. Show the reference and neighboring words when restrictions cannot be satisfied. A producer must be able to inspect and revise the choice before submission.

**Authority.** Fixed, guided and delegated decisions apply independently to structure, genre and generation prompt. Default a finished producer-supplied value to fixed. A fixed prompt reaches the generator verbatim. Guided decisions can carry free text, such as “let EDM lead and experiment with brass.” Creative latitude controls the breadth of choices left open. A provider temperature can help implement that intent. It has no authority over fixed choices. Keep permission for extra lyrical text explicit regardless of latitude. Retain the origin and placement of each line and voice.

**Fixed choices.** The [producer brief](../../src/bible_music/domain/creative_direction.py) resolves its fixed choices once when created or reopened. Only explicit `Genre:` and `Structure:` lines in a fixed prompt can settle another decision. Conflicting fixed values prevent a proposal. When values agree apart from case or surrounding whitespace, preserve the producer’s fixed genre field and the entire prompt verbatim. The [offline artist](../../src/bible_music/domain/offline_artist.py) fills open choices. The treatment checks the result against the same immutable choices. This keeps the interpretation of a prompt in one place. Save the original directions and the chosen treatment so the producer can edit the brief again. [Direction examples](../../tests/unit/domain/test_creative_direction.py) · [Reopening an approval](../../tests/component/storage_adapter/test_arrangements.py)

**Lyric sequence.** The [arrangement](../../src/bible_music/domain/arrangement.py) binds an immutable lyric sequence to the chosen treatment. First uses must account for every Scripture position exactly once. A repeat cites an exact span already used. An echo cites an earlier placement containing the words it quotes. Overlap is independent of origin. A choir can echo the opening line while the lead sings the next line. [Placement examples](../../tests/unit/domain/test_arrangement.py)

**Musical form.** Check the Scripture sections against the chosen structure. A repeated chorus needs at least two occurrences of the same span. A single terminal chorus can end with an echo. A chorus echo must follow a chorus and cite a chorus placement. It continues the section without counting as another chorus. Verse only and shared custom refrain both exclude Scripture choruses.

**Custom words.** The lyric sequence permits one custom refrain at the end. The arrangement requires that placement for the shared custom refrain structure and rejects it for every other structure. Its section must be a refrain and its text must match the producer’s permission verbatim. Even if the refrain contains a missing Scripture word, the gap remains. [Musical examples](../../tests/unit/domain/test_creative_direction.py)

**Ranking.** A genre quota could displace a stronger recording. When genre is delegated, poor results can reduce future attempts in that genre. Every eligible take still competes on its merits. Rank up to the requested number of eligible distinct takes for one song passage across all treatments under one rubric revision. A take and its repaired render can occupy one slot between them. The producer can select any finalist as keeper. Expose tied scores for audition with a deterministic display order, initially original take order. Record the audio revision that won.

**What can a saved shortlist establish?** The [comparison](../../src/bible_music/domain/finalist_list.py) uses the supplied order to break ties. The [current review lookup](../../src/bible_music/app/take_review/ports/outbound.py) supplies take registration order and then revision order. Two repairs of the same parent can form a valid [lineage](../../src/bible_music/domain/take.py) in either order. Preserving their [registration order](0010-local-sqlite-persistence.md#persisted-state) determines which wins a tie.

The selected reviews are already eligible, ordered and from distinct takes. Ranking those reviews again in displayed order reproduces the same entries. [Choosing a keeper](../domain/conditional-authority.md#judge-compare-and-choose) relies on this check. A list containing only a score of 87 would pass it even if a new review scored 96. Only a fresh comparison considers the whole current pool. [Ranking examples](../../tests/unit/domain/test_keeper_selection.py) · [Saving the choice](../../tests/unit/app/take_review/test_keeper_selection.py)

## Worked examples of song boundaries

Suppose a synthetic Bible edition contains these four verses. The verse numbers mark where each verse begins.

> **1:1** At dawn the singers gathered  
> **1:2** beside the river;  
> **1:3** then the bells rang. The choir waited; everyone listened.  
> **1:4** Dr. Vale called, “Ready?”

The producer can allow songs to end at a sentence ending, at a sentence ending or semicolon, or after any whole word. **Require a verse ending** is an independent choice. When enabled, a position must satisfy both the selected ending rule and the verse-end requirement. The same rules apply to producer-selected cuts, artist-proposed cuts, and the final word of the source passage.

### Where could a song end?

| Position | Which rules allow the song to end here? | Is it also a verse ending? |
| --- | --- | --- |
| After “gathered” in 1:1 | Only **any whole word**. The sentence continues into 1:2. | Yes |
| After “river;” in 1:2 | **Sentence ending or semicolon**, or **any whole word**. | Yes |
| After “rang.” in 1:3 | All three rules. A sentence ends partway through the verse. | No |
| After “waited;” in 1:3 | **Sentence ending or semicolon**, or **any whole word**. | No |
| After “listened.” in 1:3 | All three rules. The sentence and verse end together. | Yes |
| After “Dr.” in 1:4 | Only **any whole word**. The period belongs to an abbreviation. | No |
| After the quoted question “Ready?” in 1:4 | All three rules. The closing quotation mark belongs with the question. | Yes |

### What happens to a passage plan?

- **The producer pastes the passage before the artist arranges.** Using the synthetic edition above, the producer selects 1:1–1:4 and pastes a block of text that omits 1:3. The workbench identifies the missing verse before previewing cuts. The producer corrects the paste and pins a cut after “river;”. The sentence-ending rule flags the pin. The producer allows semicolons and approves the two song passages. The artist can then arrange the first song using the words through “river;” and linking each lyric placement to its source span.
- **A pinned cut at a semicolon.** The producer selects 1:1–1:4 and pins a cut after “river;”. With semicolons allowed and verse endings required, the plan produces two songs. The first ends after “river;” and the second after “Ready?” Switching to sentence endings only makes the pin invalid. The preview identifies the conflict and leaves the pin in place for the producer to revise.
- **A sentence ending inside a verse.** For the same source, the producer chooses sentence endings and places a cut after “rang.” The first song ends there, and the second begins with “The choir waited” and continues through “Ready?” Turning on the verse-end requirement makes that cut invalid because 1:3 continues past “rang.”
- **A source ending inside a verse.** The producer enters 1:1–3a, pastes through the end of 1:3, and chooses “rang.” as the last word. The last song can end there under the sentence-ending rule. Turning on **Require a verse ending** makes that endpoint invalid. The preview offers edits that work with the current paste and reference. [Source endpoint advice](0019-actionable-source-endpoints.md)
- **A source that ends mid-sentence.** The producer selects only 1:1 and requires sentence endings. Even with no internal cuts, the plan is invalid. Its only song would end after “gathered,” partway through a sentence. The preview identifies the source endpoint as the conflict so the producer can revise the selection or the rule.
- **A source that fits one song.** The producer selects 1:1–1:3, requires both a sentence ending and a verse ending, and chooses no internal cuts. The plan is valid as one song because “listened.” satisfies both requirements. Earlier eligible positions are available cuts, not mandatory ones.
