# Producer-supplied Scripture

Enter the translation and edition as a label, such as `NASB 1995`. References support book names, chapters, verses and inclusive ranges such as `Titus`, `Titus 1:1–2` and `Titus 1:15–2:2`.

The shared offline reference index uses the verse numbers from the December 7, 2026 World English Bible Classic snapshot, including its deuterocanonical books. It includes numbered slots whose text is empty in that edition, such as Acts 8:37. Pick a source reference that matches the numbered text you supply. [Catalog source and public-domain dedication](https://ebible.org/bible/details.php?id=eng-web)

## Paste format

Paste one block containing the verse numbers and wording. Separate each number from its words with a space or line break. Verse numbers can appear on the same line or start a new line. Across chapters, let the verse numbers restart at `1`. This synthetic paste fits `Titus 1:15–2:2`.

```text
15 At dawn the singers gathered 16 beside the river;
1 then the bells rang. 2 The choir waited.
```

Remove headings and footnotes before pasting. The parser takes the first matching number for the next expected verse. If the preview splits at a number in the wording, edit the paste to use `chapter:verse` for every marker, such as `1:15`, `1:16`, `2:1`, and `2:2`. Preview the mapping again before pinning song cuts.

## End inside a verse

Use a reference such as `Titus 1:1–3a` and include all of verse 3 in the paste. Select the last word in **Source endpoint** after previewing. The `a` marks a partial final verse. The selected word determines the exact endpoint. If the end of the source conflicts with the permitted endings, the preview offers other endpoints from the supplied text where available. **Require a verse ending** applies to the last song too.

The saved plan holds the paste and the resulting word positions. The song passage text uses the saved wording with normalized spacing for display. [Production workflow](workflows/production.md#supply-and-plan-the-source-passage)

## Index source

The packaged `eng-web_vpl.txt.gz` contains the `eng-web_vpl.txt` member from the publisher’s VPL archive compressed with `gzip -n`. The archive SHA-256 is `7101ebad4b893aefb965fcb7f067cc6a93f6d6a54cfb9e71e6e6854a3ac74773`. The extracted text SHA-256 is `05db275e551244872b303d0dc03bb7ff2a8242f6fb3b44b3daf3ad71199bddb2`. [Publisher download](https://ebible.org/Scriptures/eng-web_vpl.zip)
