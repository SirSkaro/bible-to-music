---
name: futures
description: Review a working software feature for ease of future change. Use for a features-and-futures round, a post-feature design and test review, or a refactor aimed at a concrete follow-on feature.
---

# Futures

Typically, each feature becomes harder to implement. This phenomenon is usually from top-down pressure to get features out the door. Of course, this can be avoided by sticking to software engineering principles and refactoring between features. The goal to avoid "going solid", or running out of "futures". In other words, having such a mess that changing the system is impractical or impossible. Features are good, but we need to maintain optionality. The only way to do that is to stick to design principles. The best time to do that is when writing the code. But because we're not all-knowing, the second best time is after you write the code and have learned more about both the problem space and solution space.

While it's necessary to use the roadmap of features to inform our thinking, it shouldn't fully drive the changes. Rather, this is an opportunity to look at the design of the code and find ways to improve it. It's a time to improve tests; to improve ergonomics; to improve economics.

## Class-Level Futures: Kick the Bricks

Look for concrete violations or only partial adherence to the SOLID principles. Some violations may be intentional, others may not be. For example, DIP being partially violated within modules is acceptable when it's a detail of a detail (such as invoking the constructor of a mapper class in the client's constructor); it's not a high-impact seam and adding abstraction there causes more overhead than it's worth. Reevaluate the trade-offs to see if they have changed.

This isn't an exercise in purity. It's an exercise of being practical.

## Component-Level Futures: Check the Rooms

Apply Robert Martin's component cohesion and coupling principles. Take a similar approach as you did for the class-level futures: reevaluate the trade-offs. Remember the cohesion principles fight one another.

## Domain Futures: Responsibility Check

It's very easy to let domain policy slip into the application layer/policy. Take a second look at what the app does and reevaluate if that's actually domain policy. If you see duplication, look for opportunities for localization. Don't be afraid to use all of Evans' constructs that live in the domain: entities, value objects, factories, services, etc.

## Doc Futures

Double check all docs are up-to-date. If there is opportunity for a new ADR, suggest it before writing it. If there is new, important information, suggest a home for it. Don't assume you can rely on the session history in your window to have everything you need. I typically use a different session per feature.


## Review the tests

- Look for missed behavior at the boundary that owns it. Use meaningful surviving mutations, failure paths, and state transitions to find cases that would catch a real regression. A test of an equivalent mutant adds no behavioral evidence.
- Split cases that fail for independent reasons. Use named parameters for distinct inputs that exercise the same rule. Keep a functional scenario together when its promise depends on the sequence, such as saving and reopening after a restart. Otherwise, reevaluate tests with many assertions - those are the tests that typically need splitting. Tests don't necessarily need to have only one assertion, but they should assert only a single aspect. Lean into Pytest's fixtures for setup if there may be lots of shared setup when splitting tests out.
- Identify tests that can be moved down the test pyramid. This may be used in tandem with the previous bullet point to split cases. Keep the gate economic.
- Double check you didn't miss any acceptance tests. Or, perhaps there's another acceptance scenario worth cauterizing. Remember

 Prefer doubles and recorded evidence for provider-dependent checks in this round. Follow the project's boundary between software verification and provider quality evaluation. Get authorization before any paid operation.

## Readability

If you can find a place to make the code more expressive, do so. There is often ample opportunity for this in tests, such as polishing test DSL.

## Domain

Potentially the most important step with the most consequences (and may kick off another futures cycle). After all the polish, does the domain model still meet the needs of the features? This step isn't here to suggest the domain model is wrong. What is true is that at the start of a project we have incorrect knowledge and faulty assumptions. Those get corrected as we learn the problem space and solution space. This step is to reevaluate the domain given we've updated our knowledge and assumptions. **What do we know now that we didn't know earlier, and does the domain model need to be updated to capture that?**