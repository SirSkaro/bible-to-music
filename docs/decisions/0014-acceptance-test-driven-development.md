# ADR 0014 · Drive producer-facing behavior with acceptance examples

**Decision.** Use acceptance test-driven development (ATDD) for new or changed producer-facing behavior. Before implementing the behavior, write a concrete example in the producer’s language with an independent expected result. Run it and confirm it fails for the expected reason. Use focused TDD at the smallest useful boundary to drive the example green, then refactor and rerun it. This follows Dave Farley’s approach to executable specifications. [Farley’s ATDD guide](https://continuous-delivery.co.uk/downloads/ATDD%20Guide%2026-03-21.pdf) · [Local TDD skill](../../.agents/skills/tdd/SKILL.md)

| Layer | Responsibility |
| --- | --- |
| Acceptance scenario | Describes what the producer does and what they should see. Lives under `tests/acceptance/<package>`. |
| Scenario protocol | Defines the actions and expectations in the producer’s language. A small Python `Protocol` serves as the domain-specific language. Add vocabulary as scenarios need it. |
| Driver | Translates the protocol into actions and observations at a public production interface. The Qt driver owns widget selectors, file selection and event waits. |
| System under test | Runs the production behavior through the chosen entry point. The desktop scenarios use real composition, offscreen Qt and a temporary file-backed SQLite database. Recorded observations and WAVs seeded as SQLite BLOBs supply repeatable inputs. |

**Starting state.** Farley calls for public interfaces when interacting with the application. We apply that rule to the scenario’s actions and observations, and prepare starting facts before the application uses them. The desktop scenarios seed their temporary databases with registered takes, WAVs, and any saved reviews required by the example before interacting with the screen. Keep setup code and data under `tests/`. The architecture check rejects production imports from that package. [Qt driver](../../tests/acceptance/main/qt_driver.py) · [Import check](../../tests/architecture/test_source_dependencies.py)

**Reason.** An example should fail on the behavior it specifies. The review-and-restart scenario exercises reviewing a take and reopening the persisted findings as part of one durability promise. The workspace relocation scenario moves the closed database and then auditions and exports the saved recording. A storage component test reads an independently seeded record, which catches a decoding error even when the writer makes the same mistake. [Take review scenarios](../../tests/acceptance/main/test_take_review.py) · [Storage component tests](../../tests/component/storage_adapter/test_take_reviews.py)

**Verification.** Mark examples `acceptance`, `q2`, and their execution scope. The desktop scenarios count as functional cases in the portfolio. Run `bash scripts/verify.sh --acceptance` for focused feedback and `bash scripts/verify.sh` before handoff. [Test scope and selection](0012-test-scope-and-quadrants.md)
