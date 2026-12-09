import {EditorView} from "@codemirror/view";
import {createEditorState, downloadBlob} from "./editor.js";
import {downloadText} from "./review.js";
import {undo, undoDepth} from "@codemirror/commands";
import {openSearchPanel} from "@codemirror/search";

const form = document.querySelector("[data-upload-form]");
form?.addEventListener("submit", () => {
  const button = form.querySelector("button");
  button.disabled = true;
  button.textContent = "Uploading…";
});

const waiting = document.querySelector("[data-status-url]");
if (waiting) {
  async function poll() {
    try {
      const response = await fetch(waiting.dataset.statusUrl, {cache: "no-store"});
      if (response.status === 404) {
        waiting.textContent = "This analysis expired. Please upload the file again.";
        return;
      }
      if (!response.ok) throw new Error("Status unavailable");
      const job = await response.json();
      if (["completed", "failed"].includes(job.status)) return window.location.reload();
      waiting.querySelector("[data-status-message]").textContent = job.status === "running"
        ? "Checking your references…" : "Queued. Your file will be checked shortly.";
      waiting.querySelector("[data-connection-message]").textContent = "This page updates automatically.";
    } catch {
      waiting.querySelector("[data-connection-message]").textContent = "Connection interrupted. Retrying…";
    }
    window.setTimeout(poll, 2000);
  }
  window.setTimeout(poll, 1000);
}

const parent = document.getElementById("bibtex-editor");
if (parent) {
  const data = JSON.parse(document.getElementById("document-data").textContent);
  const position = document.querySelector("[data-position]");
  const undoButton = document.querySelector("[data-undo]");
  let lastDownload = data.processed;
  let editor;

  function showPosition(state) {
    const cursor = state.selection.main.head;
    const line = state.doc.lineAt(cursor);
    position.textContent = `Ln ${line.number}, Col ${cursor - line.from + 1} · ${state.doc.lines} lines`;
    if (undoButton) undoButton.disabled = undoDepth(state) === 0;
  }

  function download() {
    const url = URL.createObjectURL(downloadBlob(editor.state));
    const link = document.createElement("a");
    link.href = url;
    link.download = data.filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    lastDownload = downloadText(editor.state);
    return true;
  }

  editor = new EditorView({
    parent,
    state: createEditorState(data.processed, data.references, update => showPosition(update.state), download),
  });
  lastDownload = downloadText(editor.state);
  showPosition(editor.state);
  undoButton?.addEventListener("click", () => { undo(editor); editor.focus(); });
  window.addEventListener("keydown", event => {
    if (!event.defaultPrevented && (event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "f") {
      event.preventDefault();
      openSearchPanel(editor);
    }
  });
  document.querySelector("[data-download]").addEventListener("click", event => {
    event.preventDefault();
    download();
  });
  window.addEventListener("beforeunload", event => {
    if (downloadText(editor.state) !== lastDownload) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
}
