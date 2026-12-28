# ADR 0014 · Drive producer-facing behavior with acceptance examples

**Decision.** Use acceptance test-driven development (ATDD) for new or changed producer-facing behavior. Before implementing the behavior, write a concrete example in the producer’s language with an independent expected result. Run it and confirm it fails for the expected reason. Use focused TDD at the smallest useful boundary to drive the example green, then refactor and rerun it. This follows Dave Farley’s approach to executable specifications. [Farley’s ATDD guide](https://continuous-delivery.co.uk/downloads/ATDD%20Guide%2026-03-21.pdf) · [Local TDD skill](../../.agents/skills/tdd/SKILL.md)

| Layer | Responsibility |
| --- | --- |
| Acceptance scenario | Describes what the producer does and what they should see. Lives under `tests/acceptance/<package>`. |
| Scenario protocol | Defines the actions and expectations in the producer’s language. A small Python `Protocol` serves as the domain-specific language. Add vocabulary as scenarios need it. |
| Driver | Translates the protocol into actions and observations at a public production interface. The Qt driver owns widget selectors, file selection and event waits. |
| Test fixtures | Prepare the workspace and control external collaborators independently of the producer driver. The scenario can name both the producer and the provider. |
| System under test | Runs the production behavior through the chosen entry point. The desktop scenarios use real composition, offscreen Qt and a temporary file-backed SQLite database. Recorded observations and WAVs seeded as SQLite BLOBs supply repeatable inputs. |

## Test fixtures and public behavior

Drive producer actions and observe their outcomes through the public application interface. Give the test separate fixtures for facts and events outside the producer’s control. Keep fixture code and data under `tests/`. The [architecture check](../../tests/architecture/test_source_dependencies.py) rejects production imports from that package.

**Persistence fixture · Starting state.** The [desktop fixtures](../../tests/acceptance/main/conftest.py) can seed registered takes, WAVs and saved reviews directly in a temporary SQLite database before the application uses them. This access is for arranging prerequisites. When the example promises a review survives restart, save it through the screen, reopen the workspace and read it through the [Qt driver](../../tests/acceptance/main/qt_driver.py). Seeding that review or asserting against its row would bypass the behavior under test.

**Provider fixture · External behavior.** Supply a separate test-only collaborator that can arrange replies, pause or interrupt an exchange and verify what reached the provider. Test setup connects it to the production adapter. Keep producer controls such as choosing a generator and requesting a performance on the scenario protocol. Keep scripting replies, releasing a stalled request and counting submissions on the provider fixture. The Qt driver needs no knowledge of HTTP.

For example, the provider receives a generation request, but the reply is lost. The producer sees uncertain acceptance and reserved funds, reopens the workspace and chooses Resume. The provider fixture verifies exactly one submission across both sessions. A correct balance on screen could hide a duplicate submission. A single submission could still leave the screen showing an incorrect balance.

Reuse the [controlled exchanges from ADR 0003](0003-replay-and-live-evaluation.md#controlled-provider-traffic) in adapter component tests and selected desktop scenarios. Keep HTTP details in the exchange scripts. Give acceptance examples only the provider vocabulary they need. Synchronize on observed events with bounded waits so tests can hold and release replies deterministically. Automated scenarios run offline, without real credentials or charges.

## Choosing a representative adapter

**Decision for 4.6.6d.5 · Revisit before enabling another paid provider.** When several implementations of a port promise the same behavior, run the shared desktop scenarios once with a representative implementation. Use [WaveSpeed](../../tests/acceptance/main/test_wavespeed_generation.py) for single-performance estimates and recovery. It is the selected route and we have sanitized examples of a real purchase. Keep [direct Mureka](../../tests/acceptance/main/test_settings.py) examples for distinct promises such as a two-performance maximum and partial delivery.

Keep protocol evidence for each implementation at the adapter boundary. For example, [fal](../../tests/component/generation_adapter/test_fal_generation.py) needs a temporary download token and [WaveSpeed](../../tests/component/generation_adapter/test_wavespeed_generation.py) must omit credentials from the media request. A [composition test](../../tests/unit/main/test_desktop_entrypoint.py) checks that both routes can coexist. A passing WaveSpeed scenario alone says nothing about fal's end-to-end wiring.

**Installed path · 4.6.6e.3.** Run those [WaveSpeed scenarios](../../tests/acceptance/main/test_wavespeed_generation.py) with the normal desktop installation. Supply the synthetic key through Settings. Replace the OS store, HTTPS connection, clock and timer at their external boundaries. Supplying a complete WaveSpeed service here would bypass the very credential binding and read-cost configuration we need to verify. Keep the explicitly absent installation for the example that reopens without its generator.

**Configuration coverage.** The [installation matrix](../../tests/functional/main/test_generator_installations.py) exercises the desktop composition and the real Settings and generation inspection use cases with controlled preferences, approvals, ledger and services. Each installation and ledger ceiling is one functional Q1 example. Four named subtests inspect the saved choices against that same installation. This catches one service displacing another without replaying the whole producer journey. Keep [invalid combinations](0022-provider-settings-and-credentials.md#installing-generators) at unit scope. Keep persistence across restarts, confirmation and delivery in the representative desktop scenarios.

This keeps the [functional portfolio](0012-test-scope-and-quadrants.md) small as providers and artist strategies multiply. Reconsider running the same scenarios against several fixture configurations if a wiring defect escapes, a second production route needs equal assurance, or a producer promise depends on the pairing. Start with the affected combinations. Keep setup in fixtures and the producer's actions independent of the selected transport.

## Rationale and verification

**Reason.** An example should fail on the behavior it specifies. The review-and-restart scenario exercises reviewing a take and reopening the persisted findings as part of one durability promise. The workspace relocation scenario moves the closed database and then auditions and exports the saved recording. A storage component test reads an independently seeded record, which catches a decoding error even when the writer makes the same mistake. [Take review scenarios](../../tests/acceptance/main/test_take_review.py) · [Storage component tests](../../tests/component/storage_adapter/test_take_reviews.py)

**Verification.** Mark examples `acceptance`, `q2`, and their execution scope. The desktop scenarios count as functional cases in the portfolio. Run `bash scripts/verify.sh --acceptance` for focused feedback and `bash scripts/verify.sh` before handoff. [Test scope and selection](0012-test-scope-and-quadrants.md)
