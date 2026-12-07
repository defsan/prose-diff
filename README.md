# prose-diff

Word-level diff review for prose in Cursor and VS Code.

AI editors show changes line by line. In a novel, one line is often a whole paragraph, so changing a single word highlights 1,500 characters. prose-diff compares the file against a snapshot of the text you last approved and shows changes **word by word**: inserted words get a green highlight and deleted words appear as red strikethrough at the exact spot. Each change can be accepted or rejected on its own.

```
…the tenth day of the case[- as]{+, and} Nate [-forgot]{+had forgotten} what his own bed felt like…
```

## Status

Early. Contents of the repo:

| Folder | What |
|---|---|
| [`prototype/`](prototype) | Python prototype of the diff engine with an HTML review page. Already works. |
| [`spike/`](spike) | A throwaway extension that logs editor and file events, used to learn how agent edits arrive compared with user typing. |

## Design (planned)

- **Baseline = snapshot of what you last approved**, stored outside git. Running the agent several times shows all pending changes against your last review. A git commit isn't a substitute, because committing would fold in edits you haven't reviewed.
- **Agent-agnostic:** the extension re-diffs whenever the text changes, whatever wrote it (Cursor agent, Cmd+K, Claude Code, Copilot, a script).
- **Your own typing** is detected and applied to the baseline, so it doesn't show up as a pending change.
- **Review:** inline highlights, next/previous change, accept or reject per change, per paragraph or for the whole file, and an optional reading-view panel.

Roadmap:
1. Event spike: find out how agent edits arrive ← *current*
2. TypeScript port of the diff engine, with tests
3. Read-only highlights, status bar, navigation
4. Accept/reject
5. Reading view, settings, packaging

## Prototype quick start

```sh
cd prototype
python3 make_edited.py samples/original.txt samples/edited.txt
python3 prosediff.py samples/original.txt samples/edited.txt --html diff.html --ansi
open diff.html
```

## License

MIT
