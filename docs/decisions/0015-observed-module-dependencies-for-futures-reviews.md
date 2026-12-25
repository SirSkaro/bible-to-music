# ADR 0015 · Review observed module dependencies during futures rounds

**Decision.** Check in an offline [module dependency matrix](../ground-truth/module-map.html) for the production Python files under `src/bible_music`. Grimp supplies direct internal imports and their source lines. The matrix includes package initializers and files with no imports or importers. Its embedded data lists paths and edges in stable order so the snapshot can be reviewed in Git.

**Use in a futures round.** After a feature passes, name a concrete next change and trace which modules it would affect. For a second listener, start with the review port and follow its importers. Compare the snapshot with the feature’s starting revision to see which dependencies the feature introduced. If a provider detail reached the use case, move its translation to the adapter and rerun the same acceptance example. The observed imports help review responsibility and dependency direction. The [architecture diagram](../architecture.drawio) also records intended boundaries and runtime collaborations, and [Import Linter](../../pyproject.toml) checks the declared contracts. The matrix covers static internal imports. Runtime injection, dynamic imports, and dependencies outside the Python package are beyond its scope.

The [change history sidequest](../futures.md#tooling-sidequest-change-by-component) proposes a complementary report on which components change together in Git. Its baseline compares the fal, WaveSpeed and exact USD changes.

**UML views.** Open the [Pyreverse package diagram](../ground-truth/packages_bible_music.html) or the [Pyreverse class diagram](../ground-truth/classes_bible_music.html) in a browser. Both load Mermaid from a CDN. Pyreverse can omit edges or reuse short module names. Use Grimp’s matrix for the file-by-file import inventory.

**Refresh.** A trusted project-local Codex Stop hook runs the generator through `.venv/bin/python` before the turn finishes. The generator reads the working tree, including uncommitted Python changes, and replaces each of the three diagrams only when its contents differ. Hook failures surface a message and allow the turn to finish. In the Codex CLI, use `/hooks` to review and trust the project hook. For changes outside Codex, run:

```sh
.venv/bin/python scripts/refresh_module_map.py
```

Open the generated HTML in a browser. Review its diff alongside source changes. The [development extras](../../pyproject.toml) pin Grimp and Pylint, which provides Pyreverse. [Codex hooks](https://developers.openai.com/codex/hooks)
