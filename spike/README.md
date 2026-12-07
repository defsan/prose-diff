# Event spike

A throwaway extension that logs every editor and file event. Its job is to answer one question before building the real extension: **how does an AI agent's edit look different from the user typing?**

It does no diffing. Its only UI is an output panel ("Prose Diff Spike") and a JSONL log file.

## Install

```sh
cd spike
npx @vscode/vsce package --allow-missing-repository --skip-license
```

In Cursor: Command Palette → **Extensions: Install from VSIX…** → pick `prose-diff-spike-0.0.1.vsix` → reload the window.

To uninstall: Extensions panel → "Prose Diff — Event Spike" → Uninstall.

## Test protocol

Open a workspace with a `.txt` file that has long paragraphs (one paragraph per line). Before each step, run **Prose Diff Spike: Add Marker** with a short note. The markers show where each step starts in the log.

| # | Marker note | Action |
|---|---|---|
| 1 | `typing` | Click into a paragraph and type a few words. Then delete a word with backspace. |
| 2 | `paste` | Copy a sentence and paste it somewhere else. |
| 3 | `undo` | Press Cmd+Z twice. |
| 4 | `agent edit, file open` | With the file open and visible, ask the agent (Agent mode) to change one word in a long paragraph and to fix punctuation in another. Wait until it finishes. **Don't** accept or reject yet. |
| 5 | `cursor accept` | Click Accept / Keep in Cursor's review UI. |
| 6 | `agent edit 2` | Ask for another small edit. |
| 7 | `cursor reject` | Click Reject / Undo in Cursor's review UI. |
| 8 | `agent edit, file closed` | Close the file's tab, then ask the agent to edit it. Reopen it afterwards. |
| 9 | `inline edit` | Select a paragraph, press Cmd+K, and ask for a rewrite. Accept it. |
| 10 | `save` | Press Cmd+S. |

Then run **Prose Diff Spike: Open Log File**, or **Reveal Log File in Finder**, and share the file.

## What the log tells us

- Which events fire for agent edits: `doc.change` (the open document's text changed) or `fs.change` (the file changed on disk), and in which order.
- Whether agent edits replace the whole document (`wholeDocReplaced`, `region`) or make small targeted edits.
- Whether the changed text is under the user's cursor (`atCursor`) and whether the editor is focused.
- Whether Cursor's review UI writes the proposed text into the real file before you accept, or keeps it in a virtual document (look for non-`file:` URIs in `doc.open` and `tabs.change`).
- What "reject" does to the file: whether it shows up as an undo or as a new edit.

**Privacy:** the log contains short previews (60 characters) of changed text. It's written only to the extension's local storage folder.
