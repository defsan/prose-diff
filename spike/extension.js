// Prose Diff — event spike.
//
// Throwaway extension that logs every editor/file event that could tell us how an
// AI agent (Cursor, Copilot, Claude Code, ...) applies edits to a text file, and
// how that differs from the user typing. No diffing, no UI beyond an output panel.
//
// Output: "Prose Diff Spike" output channel + a JSONL file (command:
// "Prose Diff Spike: Open Log File").

const vscode = require("vscode");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const PREVIEW = 60;          // chars of changed text to include in the log
let channel, logPath, t0;
const lastText = new Map();  // uri -> last seen text, to measure what really changed

function hash(s) {
  return crypto.createHash("sha1").update(s).digest("hex").slice(0, 8);
}

function preview(s) {
  const flat = s.replace(/\n/g, "⏎");
  return flat.length > PREVIEW ? flat.slice(0, PREVIEW) + `…(+${flat.length - PREVIEW})` : flat;
}

function interesting(uri) {
  // Log every scheme except our own output channel; agents may use virtual schemes.
  return uri && !(uri.scheme === "output" && uri.path.includes("Prose Diff Spike"));
}

function short(uri) {
  if (!uri) return null;
  if (uri.scheme === "file") return vscode.workspace.asRelativePath(uri);
  return `${uri.scheme}:${uri.path}${uri.query ? "?" + uri.query.slice(0, 40) : ""}`;
}

function log(event, data = {}) {
  const rec = { t: Date.now() - t0, event, ...data };
  const line = JSON.stringify(rec);
  channel.appendLine(line);
  try { fs.appendFileSync(logPath, line + "\n"); } catch (_) { /* best effort */ }
}

/** Common prefix / suffix between two strings: shows the real changed region. */
function changedRegion(a, b) {
  let p = 0;
  const max = Math.min(a.length, b.length);
  while (p < max && a[p] === b[p]) p++;
  let s = 0;
  while (s < max - p && a[a.length - 1 - s] === b[b.length - 1 - s]) s++;
  return { prefix: p, suffix: s, removed: a.length - p - s, inserted: b.length - p - s };
}

function editorContext(doc) {
  const active = vscode.window.activeTextEditor;
  const isActive = !!active && active.document === doc;
  return {
    windowFocused: vscode.window.state.focused,
    isActiveEditor: isActive,
    visible: vscode.window.visibleTextEditors.some((e) => e.document === doc),
    selections: isActive
      ? active.selections.map((s) => [s.start.line, s.start.character, s.end.line, s.end.character])
      : null,
    _active: isActive ? active : null,
  };
}

function touchesSelection(editor, range) {
  if (!editor) return false;
  return editor.selections.some((sel) => {
    const grown = new vscode.Range(
      sel.start.translate(0, -Math.min(sel.start.character, 1)),
      sel.end.translate(0, 1)
    );
    return !!grown.intersection(range) || sel.contains(range.start) || range.contains(sel.active);
  });
}

function activate(context) {
  t0 = Date.now();
  channel = vscode.window.createOutputChannel("Prose Diff Spike");
  fs.mkdirSync(context.globalStorageUri.fsPath, { recursive: true });
  logPath = path.join(context.globalStorageUri.fsPath, `spike-${new Date().toISOString().replace(/[:.]/g, "-")}.jsonl`);

  log("activate", { app: vscode.env.appName, version: vscode.version, logPath });
  channel.show(true);

  for (const doc of vscode.workspace.textDocuments) lastText.set(doc.uri.toString(), doc.getText());

  const sub = (d) => context.subscriptions.push(d);

  // --- buffer-level changes: typing, agent edits to open buffers, reloads from disk
  sub(vscode.workspace.onDidChangeTextDocument((e) => {
    const doc = e.document;
    if (!interesting(doc.uri) || e.contentChanges.length === 0) return;
    const key = doc.uri.toString();
    const before = lastText.get(key) ?? "";
    const after = doc.getText();
    lastText.set(key, after);

    const ctx = editorContext(doc);
    const changes = e.contentChanges.map((c) => ({
      range: [c.range.start.line, c.range.start.character, c.range.end.line, c.range.end.character],
      rangeLength: c.rangeLength,
      textLength: c.text.length,
      text: preview(c.text),
      atCursor: touchesSelection(ctx._active, c.range),
    }));
    delete ctx._active;

    log("doc.change", {
      uri: short(doc.uri),
      version: doc.version,
      reason: e.reason === undefined ? null : e.reason === 1 ? "undo" : "redo",
      isDirty: doc.isDirty,
      docLength: after.length,
      nChanges: changes.length,
      wholeDocReplaced: changes.length === 1 && changes[0].rangeLength === before.length && before.length > 0,
      region: changedRegion(before, after),
      hashBefore: hash(before),
      hashAfter: hash(after),
      ...ctx,
      changes: changes.slice(0, 20),
      truncatedChanges: Math.max(0, changes.length - 20),
    });
  }));

  sub(vscode.workspace.onDidOpenTextDocument((doc) => {
    if (!interesting(doc.uri)) return;
    lastText.set(doc.uri.toString(), doc.getText());
    log("doc.open", { uri: short(doc.uri), languageId: doc.languageId, length: doc.getText().length, isDirty: doc.isDirty });
  }));
  sub(vscode.workspace.onDidCloseTextDocument((doc) => {
    if (!interesting(doc.uri)) return;
    log("doc.close", { uri: short(doc.uri) });
  }));
  sub(vscode.workspace.onDidSaveTextDocument((doc) => {
    log("doc.save", { uri: short(doc.uri), hash: hash(doc.getText()), ...strip(editorContext(doc)) });
  }));
  sub(vscode.workspace.onWillSaveTextDocument((e) => {
    log("doc.willSave", { uri: short(e.document.uri), reason: ["?", "manual", "afterDelay", "focusOut"][e.reason] ?? e.reason });
  }));

  // --- workspace edit API (some agents use applyEdit → these fire)
  sub(vscode.workspace.onWillCreateFiles?.((e) => log("files.willCreate", { files: e.files.map(short) })) ?? noop());
  sub(vscode.workspace.onDidCreateFiles((e) => log("files.didCreate", { files: e.files.map(short) })));
  sub(vscode.workspace.onDidDeleteFiles((e) => log("files.didDelete", { files: e.files.map(short) })));
  sub(vscode.workspace.onDidRenameFiles((e) => log("files.didRename", { files: e.files.map((f) => [short(f.oldUri), short(f.newUri)]) })));

  // --- disk-level changes: catches agents that write files directly
  const watcher = vscode.workspace.createFileSystemWatcher("**/*");
  const onFs = (kind) => (uri) => {
    if (/[\\/](\.git|node_modules)[\\/]/.test(uri.fsPath)) return;
    let size = null, mtime = null, diskHash = null, bufferMatchesDisk = null;
    try {
      const st = fs.statSync(uri.fsPath);
      if (st.isDirectory()) return;
      size = st.size; mtime = st.mtimeMs;
      if (size < 2_000_000) {
        const disk = fs.readFileSync(uri.fsPath, "utf8");
        diskHash = hash(disk);
        const open = vscode.workspace.textDocuments.find((d) => d.uri.fsPath === uri.fsPath);
        if (open) bufferMatchesDisk = open.getText() === disk;
      }
    } catch (_) { /* deleted */ }
    log(`fs.${kind}`, { uri: short(uri), size, mtime, diskHash, bufferMatchesDisk });
  };
  watcher.onDidChange(onFs("change"));
  watcher.onDidCreate(onFs("create"));
  watcher.onDidDelete(onFs("delete"));
  sub(watcher);

  // --- editors and tabs: agent review UIs often open diff tabs or virtual documents
  sub(vscode.window.onDidChangeActiveTextEditor((ed) => log("editor.active", { uri: short(ed?.document.uri) })));
  sub(vscode.window.onDidChangeVisibleTextEditors((eds) => log("editor.visible", { uris: eds.map((e) => short(e.document.uri)) })));
  sub(vscode.window.onDidChangeWindowState((s) => log("window.state", { focused: s.focused })));
  if (vscode.window.tabGroups) {
    sub(vscode.window.tabGroups.onDidChangeTabs((e) => {
      const desc = (tab) => ({ label: tab.label, input: describeTabInput(tab.input), dirty: tab.isDirty, preview: tab.isPreview });
      log("tabs.change", { opened: e.opened.map(desc), closed: e.closed.map(desc), changed: e.changed.map(desc) });
    }));
  }

  // --- manual markers so the log can be lined up with what the user did
  sub(vscode.commands.registerCommand("proseDiffSpike.mark", async () => {
    const note = await vscode.window.showInputBox({ prompt: "Marker note (e.g. 'asking agent to edit', 'clicked reject')" });
    log("MARK", { note: note ?? "" });
  }));
  sub(vscode.commands.registerCommand("proseDiffSpike.openLog", async () => {
    const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(logPath));
    vscode.window.showTextDocument(doc, { preview: false });
  }));
  sub(vscode.commands.registerCommand("proseDiffSpike.revealLog", () => {
    vscode.commands.executeCommand("revealFileInOS", vscode.Uri.file(logPath));
  }));
}

function describeTabInput(input) {
  if (!input) return null;
  if (input instanceof vscode.TabInputText) return { type: "text", uri: short(input.uri) };
  if (input instanceof vscode.TabInputTextDiff) return { type: "diff", original: short(input.original), modified: short(input.modified) };
  if (vscode.TabInputTextMultiDiff && input instanceof vscode.TabInputTextMultiDiff) return { type: "multiDiff" };
  if (input instanceof vscode.TabInputWebview) return { type: "webview", viewType: input.viewType };
  if (input instanceof vscode.TabInputCustom) return { type: "custom", viewType: input.viewType, uri: short(input.uri) };
  return { type: input.constructor?.name ?? "unknown" };
}

function strip(ctx) { delete ctx._active; return ctx; }
function noop() { return { dispose() {} }; }

function deactivate() {}

module.exports = { activate, deactivate };
