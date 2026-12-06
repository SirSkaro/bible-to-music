---
name: futures
description: Review a working software feature for ease of future change. Use for a features-and-futures round, a post-feature design and test review, or a refactor aimed at a concrete follow-on feature.
---

# Futures

Start from a working feature and the behavioral examples that establish it. Use the feature diff, its verification results, and the roadmap or the user's next goal. Pick a concrete next change. If the next step is uncertain, state the assumption behind the review and tie each proposed change to a specific trigger.

## Trace the next change

Follow the feature from its normal entry point through the relevant use cases, domain decisions, ports, and adapters. Identify which modules the next change would touch and why. When the repo maintains an import graph, compare it with the feature's starting revision. Check runtime composition and injected behavior in the source as well.

Apply SOLID and component cohesion and coupling principles where the trace exposes a consequence.

- When a business rule changes, look for every place that would need to agree. Domain code owns business invariants and what counts as equivalent evidence. The application owns request validation, sequencing, and coordination of persistence. Adapters translate external representations. Preserve distinctions such as comparing lyrics for a match and comparing recorded evidence for immutable identity.
- When a caller or provider changes, check whether the existing contract can support it. Trace inputs, outputs, error semantics, and policy ownership. A second implementation should honor the same consumer expectations and require changes at the seam where it is selected.
- When a dependency spreads a change, ask which parts really change together and which consumers need each capability. Check for cycles, dependencies on replaceable details, and unrelated infrastructure that a small caller must bring along. Use the likely change to judge the cost of a new abstraction or boundary.

## Decide when to act

For a review request, report the finding, its source, the behavior at stake, and the next change that would make it costly. When edits are in scope, use the smallest change that fixes a demonstrated problem or removes friction from a concrete next step. Preserve established behavior and public contracts unless the request calls for a change.

Defer larger changes that depend on a new workflow, provider, persistence model, or second consumer until that trigger is real. Check assumptions with a small probe, an existing example, or a test double when the answer could change the decision. Finish the round when the remaining changes have clear triggers and the feature can move forward.

## Review the tests

- Look for missed behavior at the boundary that owns it. Use meaningful surviving mutations, failure paths, and state transitions to find cases that would catch a real regression. A test of an equivalent mutant adds no behavioral evidence.
- Split cases that fail for independent reasons. Use named parameters for distinct inputs that exercise the same rule. Keep an end-to-end scenario together when its promise depends on the sequence, such as saving and reopening after a restart.
- Move a test down when a smaller boundary proves the same guarantee. Test domain rules and pure projections with values, use-case orchestration with port doubles, and adapter behavior at its own interface. Use functional coverage where the guarantee depends on production wiring, real I/O, or the full workflow.

For a test addition, show that it detects the defect or a deliberate faulty variant when practical. Rerun the affected examples and the project's verification gate after edits. Prefer doubles and recorded evidence for provider-dependent checks in this round. Follow the project's boundary between software verification and provider quality evaluation. Get authorization before any paid operation.

## Worked example

Tracing a possible second listener in Bible Music exposed inconsistent word equivalence. Canned observations showed that a typographic apostrophe could mask a genuine omission. The review domain took ownership of comparison, and the listener adapter kept decoding its provider's words and timings. The live command also began validating the exact take and arrangement before dispatch. Durable take lineage could wait until a generated or repaired take needed it. Paid-operation handling belonged with the first billable provider.

The test review then used a surviving mutation to find a missed ambiguity late in a repeated phrase. It split timing inputs into named adapter cases, split desktop worker behavior from playback, and moved wrong-WAV feedback to a desktop component test. The real-file adapter still proved digest rejection, and the functional scenario still proved recovery of a moved WAV.
