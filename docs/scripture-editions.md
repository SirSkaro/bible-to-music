# Offline Scripture editions

The workbench bundles the public-domain World English Bible Classic, including its deuterocanonical books. It resolves full book names, chapter and verse references, and inclusive ranges such as `Titus 1:1–2` and `Titus 1:5–2:3`. The edition index comes from the publisher's verse-per-line text. Verse numbers with empty text, such as Sirach 1:5, have no selectable word range. Each word occupies an edition-wide position. The adapter supplies punctuation and verse-ending facts to the passage plan. [Edition details and public-domain dedication](https://ebible.org/bible/details.php?id=eng-web)

Edition ID `eng-web-classic-2026-12-07` identifies the December 7, 2026 publisher snapshot and this edition's word offsets. Keep that identity and its text and offsets available to existing passage plans. A later text snapshot or word segmentation change needs its own edition ID.

The packaged `eng-web_vpl.txt.gz` contains the unmodified `eng-web_vpl.txt` member from the publisher's VPL archive, compressed with `gzip -n`. The archive SHA-256 is `7101ebad4b893aefb965fcb7f067cc6a93f6d6a54cfb9e71e6e6854a3ac74773`. The extracted text SHA-256 is `05db275e551244872b303d0dc03bb7ff2a8242f6fb3b44b3daf3ad71199bddb2`. [Publisher download](https://ebible.org/Scriptures/eng-web_vpl.zip)

## Producer-supplied editions

The planned workflow for NASB 1995, ESV 2016, and LSB uses text the producer pastes directly. The edition and reference identify the source passage, and the offline index checks its verse coverage. The producer obtains any permissions needed for their intended use. [Production workflow](workflows/production.md#supply-and-plan-the-source-passage)
