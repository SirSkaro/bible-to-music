# ADR 0019 · Offer actionable source endpoints

## Context

A sentence can end inside a verse. The passage plan already uses word positions to validate song cuts and the last word of the source passage. The planner also needs to tell the producer which edits they can make with the current paste and reference.

## Decision

The domain owns ending legality. It reports the conflict at the selected word and the legal earlier and later positions in the mapped text. The same song boundary policy covers a manually selected endpoint, an endpoint suggested by the preview, and a song cut.

The application resolves a reference such as `Titus 1:1–3a` through the whole final verse and asks the producer to choose a word inside that verse. It returns typed endpoint choices and advice in the passage preview view. For a conflict, it offers the domain’s legal endings that fit the requested reference and leave each existing cut inside the source. When no endpoint edit fits, it asks the producer to revisit the range, permitted endings, or pins. The desktop labels the choices and submits the selected position through the usual preview and save ports. [Application view mapping](0008-application-view-mapping.md)

The suffix `a` labels a partial final verse. The exact endpoint is a word offset in the resolved paste. Map the full verse before selecting the source so the ending facts retain the true verse boundary. Approval saves the original paste, the selected word range and its mapped words using the existing passage plan schema. Reopening uses the stored mapping. [SQLite persistence](0010-local-sqlite-persistence.md)

## Consequences

A new ending policy belongs in the domain and applies to both manual selection and advice. A new reference notation changes how the application resolves an endpoint. Button text and choice layout belong to the desktop. Application tests exercise the availability of edits and preservation of cuts. Desktop examples exercise choosing a suggested endpoint, typing a partial reference, and reopening the approved span. [Passage planning examples](../../tests/acceptance/main/test_passages_home.py)
