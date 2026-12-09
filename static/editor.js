import {EditorState} from "@codemirror/state";
import {EditorView, drawSelection, keymap, lineNumbers} from "@codemirror/view";
import {defaultKeymap, history, historyKeymap, indentWithTab} from "@codemirror/commands";
import {downloadText, referenceReview} from "./review.js";
import {arrangeProposals} from "./proposals.js";
import {referenceSearch} from "./search.js";
import {searchKeymap} from "@codemirror/search";

const darkTheme = EditorView.theme({
  "&": {height: "100%", color: "#e4ddec", backgroundColor: "#19151f", fontSize: "13px"},
  ".cm-scroller": {overflow: "auto", fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace", lineHeight: "1.7"},
  ".cm-content": {padding: "14px 0", caretColor: "#d4b5ff"},
  ".cm-line": {padding: "0 24px"},
  ".cm-gutters": {backgroundColor: "#17121d", color: "#796989", borderRight: "1px solid #302739"},
  ".cm-lineNumbers .cm-gutterElement": {padding: "0 10px", minWidth: "42px"},
  ".cm-cursor": {borderLeftColor: "#d4b5ff"},
  ".cm-selectionBackground, &.cm-focused .cm-selectionBackground": {backgroundColor: "#62458166"},
}, {dark: true});

export function createEditorState(processed, references = [], onUpdate = () => {}, onSave = () => false) {
  const arranged = arrangeProposals(processed, references);
  return EditorState.create({
    doc: arranged.processed,
    extensions: [
      lineNumbers(), drawSelection(), history(), darkTheme,
      EditorView.contentAttributes.of({"aria-label": "BibTeX editor", spellcheck: "false"}),
      keymap.of([{key: "Mod-s", run: onSave}, ...searchKeymap, ...defaultKeymap, ...historyKeymap, indentWithTab]),
      referenceReview(arranged.references),
      referenceSearch(),
      EditorView.updateListener.of(onUpdate),
    ],
  });
}

export function downloadBlob(state) {
  return new Blob([downloadText(state)], {type: "application/x-bibtex;charset=utf-8"});
}
