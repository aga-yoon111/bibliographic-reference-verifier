import assert from "node:assert/strict";
import test from "node:test";
import {redo, undo} from "@codemirror/commands";
import {createEditorState, downloadBlob} from "../static/editor.js";
import {acceptProposal, changedLines, maintainReference, revertLine, reviewField} from "../static/review.js";
import {proposalChanges, readFields} from "../static/proposals.js";
import {SearchQuery, getSearchQuery, setSearchQuery} from "@codemirror/search";

const original = "@article{example,\n  title = {Example},\n  year = {2015}\n}\n";
const processed = original.replace("2015", "2020");

function reference(text, overrides = {}) {
  return {key: "example", from: 0, to: text.trimEnd().length,
    original: original.trimEnd(), status: "verified", source: "crossref", confidence: .99, issues: [], warnings: [], ...overrides};
}

function stateFor(text = processed, overrides = {}) {
  return createEditorState(text, [reference(text, overrides)]);
}

function actionLines(state) {
  const lines = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (from, _to, value) => {
    if (value.spec.widget?.constructor.name === "LineRevert") lines.push(state.doc.lineAt(from).number);
  });
  return lines;
}

test("deleting a brace while typing does not add actions to untouched fields", () => {
  const source = "@article{example,\n  author = {Smith},\n  title = {A title},\n  year = {2024},\n  journal = {A journal}\n}\n";
  let state = stateFor(source, {original: source.trimEnd()});
  const from = source.indexOf("Smith}") + 5;
  state = state.update({changes: {from, to: from + 1}}).state;
  assert.deepEqual(actionLines(state), [2]);
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
  assert.equal(state.doc.toString(), source);
  assert.deepEqual(actionLines(state), []);
  assert.equal(undo(view), true);
  assert.deepEqual(actionLines(state), [2]);
});

test("editing any value character affects only its own row, even with incomplete syntax", () => {
  const source = "@article{example,\n  author = {Smith},\n  title = {A title},\n  year = {2024},\n  journal = {A journal}\n}\n";
  const initial = stateFor(source, {original: source.trimEnd()});
  for (const field of readFields(source)) {
    for (let from = field.valueFrom; from < field.valueTo; from++) {
      if (/\s/.test(source[from])) continue;
      const edited = initial.update({changes: {from, to: from + 1}}).state;
      assert.deepEqual(actionLines(edited), [initial.doc.lineAt(from).number], `Deleted ${source[from]} at ${from}`);
    }
  }
});

test("editing a row preserves existing automatic actions and other references", () => {
  const source = "@article{example,\n  author = {Smith},\n  title = {A title},\n  year = {2024},\n  journal = {A journal}\n}\n";
  const first = source.replace("  journal", "  volume = {4},\n  journal");
  const second = source.replace("example", "second");
  let state = createEditorState(first + "\n" + second, [reference(first, {original: source.trimEnd()}), reference(second, {
    key: "second", from: first.length + 1, to: first.length + 1 + second.trimEnd().length, original: second.trimEnd(),
  })]);
  const baseline = actionLines(state);
  assert.deepEqual(baseline, [5]);
  const from = state.doc.toString().indexOf("Smith}") + 5;
  state = state.update({changes: {from, to: from + 1}}).state;
  assert.deepEqual(actionLines(state), [2, ...baseline]);
  assert.equal(state.doc.sliceString(state.field(reviewField).references[1].from), second);
});

test("incomplete edits preserve yellow proposals and accepting them preserves other text", () => {
  const source = "@article{example,\n  author = {Smith},\n  year = {2024}\n}\n";
  const processed = source.replace("  year", "  x-suggested-author = {Jane Smith},\n  year");
  let state = stateFor(processed, {original: source.trimEnd()});
  const from = state.doc.toString().indexOf("2024}") + 4;
  state = state.update({changes: {from, to: from + 1}}).state;
  const proposals = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (position, _to, value) => {
    if (value.spec.class === "reference-proposal") proposals.push(state.doc.lineAt(position).number);
  });
  assert.deepEqual(proposals, [3]);
  assert.deepEqual(actionLines(state), [4]);
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), true);
  assert.match(state.doc.toString(), /author = \{Jane Smith\}/);
  assert.match(state.doc.toString(), /year = \{2024\n/);
  assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
  assert.match(state.doc.toString(), /x-suggested-author = \{Jane Smith\}/);
});

test("a deleted row does not give the next unchanged row a revert action", () => {
  let state = stateFor(original);
  const line = state.doc.line(2);
  state = state.update({changes: {from: line.from, to: line.to + 1}}).state;
  assert.deepEqual(actionLines(state), []);
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(revertLine(view, "example", state.doc.line(2).from), false);
  assert.equal(undo(view), true);
  assert.equal(state.doc.toString(), original);
});

test("an incomplete edited proposal stays yellow but cannot be accepted", () => {
  const source = "@article{example,\n  author = {Smith}\n}\n";
  const text = source.replace("{Smith}", "{Smith},\n  x-suggested-author = {Jane Smith}");
  let state = stateFor(text, {original: source.trimEnd()});
  const from = state.doc.toString().indexOf("Jane Smith}") + "Jane Smith".length;
  state = state.update({changes: {from, to: from + 1}}).state;
  const before = state.doc.toString();
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), false);
  assert.equal(state.doc.toString(), before);
  assert.deepEqual(actionLines(state), []);
});

test("reverting a field name or assignment edit restores only that row", () => {
  for (const replacement of ["authors =", "author "]) {
    const source = "@article{example,\n  author = {Smith},\n  year = {2024}\n}\n";
    let state = stateFor(source, {original: source.trimEnd()});
    const from = source.indexOf("author =");
    state = state.update({changes: {from, to: from + "author =".length, insert: replacement}}).state;
    assert.deepEqual(actionLines(state), [2]);
    assert.deepEqual(changedLines(state.doc, state.field(reviewField).references[0]).get(state.doc.line(2).from), ["  author = {Smith},"]);
    const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
    assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
    assert.equal(state.doc.toString(), source);
  }
});

test("a revert on a row with multiple fields restores that row", () => {
  const source = "@article{example, author = {Smith}, year = {2024}}\n";
  let state = stateFor(source.replace("2024", "2025"), {original: source.trimEnd()});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(revertLine(view, "example", 0), true);
  assert.equal(state.doc.toString(), source);
});

test("only the changed line is green and has its own original text", () => {
  const state = stateFor();
  const ref = state.field(reviewField).references[0];
  const lines = changedLines(state.doc, ref);
  assert.equal(lines.size, 1);
  assert.deepEqual(lines.get(state.doc.line(3).from), ["  year = {2015}"]);
  const classes = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (_from, _to, value) => {
    if (value.spec.class) classes.push(value.spec.class);
  });
  assert.deepEqual(classes, ["reference-changed"]);
});

test("writer indentation changes do not create green lines or original rows", () => {
  const text = original.replaceAll("\n  ", "\n\t").replace("{2015}", "{2015}   ");
  const state = stateFor(text);
  const ref = state.field(reviewField).references[0];
  assert.equal(changedLines(state.doc, ref).size, 0);
  const changes = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (_from, _to, value) => {
    if (value.spec.class === "reference-changed" || value.spec.widget?.constructor.name === "OriginalLine") changes.push(value);
  });
  assert.equal(changes.length, 0);
});

test("a real correction still shows only its own original after reindentation", () => {
  const text = processed.replaceAll("\n  ", "\n\t");
  const state = stateFor(text);
  const lines = changedLines(state.doc, state.field(reviewField).references[0]);
  assert.equal(lines.size, 1);
  assert.deepEqual(lines.get(state.doc.line(3).from), ["  year = {2015}"]);
});

test("whitespace changes inside a field value remain visible", () => {
  const before = original.replace("Example", "Two words");
  const text = before.replace("Two words", "Two  words");
  const state = stateFor(text, {original: before.trimEnd()});
  const lines = changedLines(state.doc, state.field(reviewField).references[0]);
  assert.equal(lines.size, 1);
  assert.deepEqual(lines.get(state.doc.line(2).from), ["  title = {Two words},"]);
});

test("the original is a display-only block directly below the changed line", async () => {
  for (const status of ["verified", "needs_review"]) {
    const state = stateFor(processed, {status});
    const previews = [];
    state.field(reviewField).decorations.between(0, state.doc.length, (from, _to, value) => {
      if (value.spec.widget?.constructor.name === "OriginalLine") previews.push({from, spec: value.spec});
    });
    assert.equal(previews.length, 1);
    assert.equal(previews[0].from, state.doc.line(4).from);
    assert.equal(previews[0].spec.block, true);
    assert.equal(previews[0].spec.side, -3);
    assert.equal(previews[0].spec.widget.text, "  year = {2015}");
    assert.equal(await downloadBlob(state).text(), processed);
  }
});

test("inserting text within a line shows the original, but entirely added lines do not", () => {
  let state = stateFor(original);
  const title = original.indexOf("Example");
  state = state.update({changes: {from: title, insert: "New "}}).state;
  assert.deepEqual(changedLines(state.doc, state.field(reviewField).references[0]).get(state.doc.line(2).from), ["  title = {Example},"]);
  state = stateFor(original);
  state = state.update({changes: {from: state.doc.line(3).from, insert: "  volume = {12},\n"}}).state;
  assert.deepEqual(changedLines(state.doc, state.field(reviewField).references[0]).get(state.doc.line(3).from), []);
});

test("added lines update the diff without moving or modifying the original", async () => {
  let state = stateFor(original);
  const position = state.doc.line(3).from;
  const added = "  volume = {12},\n  pages = {100--120},\n";
  state = state.update({changes: {from: position, insert: added}}).state;
  const ref = state.field(reviewField).references[0];
  assert.equal(ref.original, original.trimEnd());
  assert.equal(state.doc.lines, original.split("\n").length + 2);
  assert.ok(changedLines(state.doc, ref).size >= 2);
  assert.equal(await downloadBlob(state).text(), original.replace("  year", added + "  year"));
  state = state.update({changes: {from: position, to: position + added.length}}).state;
  assert.equal(changedLines(state.doc, state.field(reviewField).references[0]).size, 0);
});

test("deleted lines can be inspected but are excluded from download", async () => {
  let state = stateFor(original);
  const line = state.doc.line(2);
  state = state.update({changes: {from: line.from, to: line.to + 1}}).state;
  assert.match([...changedLines(state.doc, state.field(reviewField).references[0]).values()].flat().join("\n"), /title = \{Example\}/);
  assert.equal(await downloadBlob(state).text(), "@article{example,\n  year = {2015}\n}\n");
});

test("manual edits update download and normal undo restores the text", async () => {
  let state = stateFor();
  const from = processed.indexOf("2020");
  state = state.update({changes: {from, to: from + 4, insert: "2024"}, userEvent: "input"}).state;
  assert.match(await downloadBlob(state).text(), /2024/);
  assert.equal(undo({state, dispatch: transaction => { state = transaction.state; }}), true);
  assert.equal(await downloadBlob(state).text(), processed);
});

test("not found entries are red, locked, have no original comparison rows, and are excluded", async () => {
  let state = stateFor(processed, {status: "not_found"});
  const before = state.doc.toString();
  const from = before.indexOf("2020");
  state = state.update({changes: {from, to: from + 4, insert: "2024"}}).state;
  assert.equal(state.doc.toString(), before);
  assert.equal((await downloadBlob(state).text()).trim(), "");
  const decorations = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (_from, _to, value) => decorations.push(value));
  assert.equal(decorations.filter(value => value.spec.class === "reference-not-found").length, 4);
  assert.equal(decorations.filter(value => value.spec.widget?.constructor.name === "OriginalLine").length, 0);
});

test("maintaining a not found entry unlocks it and includes subsequent edits", async () => {
  let state = stateFor(processed, {status: "not_found"});
  state = state.update({effects: maintainReference.of("example")}).state;
  assert.equal(await downloadBlob(state).text(), processed);
  const from = processed.indexOf("2020");
  state = state.update({changes: {from, to: from + 4, insert: "2024"}}).state;
  assert.match(await downloadBlob(state).text(), /2024/);
  const ref = state.field(reviewField).references[0];
  assert.equal(ref.status, "not_found");
  assert.equal(ref.maintained, true);
});

test("editing another reference keeps locked ranges and metadata aligned", async () => {
  const second = original.replace("example", "second");
  const text = processed + "\n" + second;
  let state = createEditorState(text, [reference(processed), reference(second, {
    key: "second", from: processed.length + 1, to: processed.length + 1 + second.trimEnd().length,
    original: second.trimEnd(), status: "not_found",
  })]);
  const insertion = "  volume = {7},\n";
  state = state.update({changes: {from: state.doc.line(2).from, insert: insertion}}).state;
  const locked = state.field(reviewField).references[1];
  assert.equal(state.doc.sliceString(locked.from, locked.to), second.trimEnd());
  assert.doesNotMatch(await downloadBlob(state).text(), /@article\{second/);
  state = state.update({changes: {from: 0, to: state.doc.length, insert: ""}}).state;
  assert.match(state.doc.toString(), /@article\{second/);
  state = state.update({effects: maintainReference.of("second")}).state;
  assert.match(await downloadBlob(state).text(), /@article\{second/);
});

test("failed lookups and review candidates remain editable and included", async () => {
  for (const overrides of [{status: "needs_review"}, {status: "not_found", warnings: [{source: "crossref", message: "Offline"}]}]) {
    let state = stateFor(processed, overrides);
    state = state.update({changes: {from: processed.indexOf("2020"), insert: "1"}}).state;
    assert.match(await downloadBlob(state).text(), /12020/);
  }
});

test("download preserves Unicode without exporting review widgets", async () => {
  const text = original.replace("Example", "José García");
  const file = downloadBlob(stateFor(text));
  assert.equal(await file.text(), text);
  assert.match(file.type, /^application\/x-bibtex/);
  assert.doesNotMatch(await file.text(), /Confidence|Maintain not found|<pre>/);
});

const authorOriginal = "@article{example,\n  author = {Original Author},\n  year = {2020}\n}\n";
const authorProposal = authorOriginal.replace("year = {2020}", "year = {2020},\n  x-suggested-author = {Proposed Author}");

test("suggestions are yellow editable lines and do not apply themselves", async () => {
  let state = stateFor(authorProposal, {original: authorOriginal.trimEnd()});
  const colors = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (from, _to, value) => {
    if (value.spec.class === "reference-proposal") colors.push(from);
  });
  assert.deepEqual(colors, [state.doc.line(3).from]);
  const from = state.doc.toString().indexOf("Proposed Author");
  state = state.update({changes: {from, to: from + "Proposed Author".length, insert: "Reviewed Author"}}).state;
  assert.match(await downloadBlob(state).text(), /author = \{Original Author\}/);
  assert.match(await downloadBlob(state).text(), /x-suggested-author = \{Reviewed Author\}/);
});

test("accepting a reviewed proposal updates the real field and undo restores the proposal", async () => {
  let state = stateFor(authorProposal, {original: authorOriginal.trimEnd()});
  const initial = state.doc.toString();
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), true);
  assert.match(await downloadBlob(state).text(), /author = \{Proposed Author\}/);
  assert.doesNotMatch(await downloadBlob(state).text(), /x-suggested-author/);
  assert.equal(undo(view), true);
  assert.equal(state.doc.toString(), initial);
  assert.equal(redo(view), true);
  assert.match(state.doc.toString(), /author = \{Proposed Author\}/);
});

test("accepting supports missing fields, multiline values, nested braces, and quoted values", () => {
  for (const value of ['{First Author and\n    Second {Family} Author}', '"Quoted Author"', '{First Author} # otherAuthors']) {
    const text = `@article{example,\n  title = {A title containing author = {literal text}},\n  x-suggested-author = ${value}\n}\n`;
    const state = stateFor(text);
    const ref = state.field(reviewField).references[0];
    const changes = proposalChanges(state.doc, ref, "author");
    const next = state.update({changes}).state;
    const fields = readFields(next.doc.toString());
    assert.equal(fields.length, 2);
    assert.equal(fields[1].name, "author");
    assert.equal(next.doc.sliceString(fields[1].valueFrom, fields[1].valueTo), value);
  }
});

test("multiple proposals are accepted and undone independently", () => {
  const text = authorProposal.replace("{Proposed Author}", "{Proposed Author},\n  x-suggested-year = {2021}");
  let state = stateFor(text, {original: authorOriginal.trimEnd()});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), true);
  assert.match(state.doc.toString(), /x-suggested-year = \{2021\}/);
  assert.match(state.doc.toString(), /year = \{2020\}/);
  assert.equal(acceptProposal(view, "example", "year"), true);
  assert.doesNotMatch(state.doc.toString(), /x-suggested-/);
  assert.match(state.doc.toString(), /year = \{2021\}/);
  assert.equal(undo(view), true);
  assert.match(state.doc.toString(), /author = \{Proposed Author\}/);
  assert.match(state.doc.toString(), /x-suggested-year = \{2021\}/);
});

test("incomplete proposals and locked references cannot be accepted", () => {
  for (const state of [stateFor(authorProposal, {status: "not_found"}), stateFor(authorProposal.replace("{Proposed Author}", "{Unclosed"))]) {
    const view = {state, dispatch() { assert.fail("An invalid or locked proposal was applied"); }};
    assert.equal(acceptProposal(view, "example", "author"), false);
  }
});

test("the keep decision can be undone and redone", async () => {
  let state = stateFor(processed, {status: "not_found"});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  view.dispatch({effects: maintainReference.of("example")});
  assert.equal(await downloadBlob(state).text(), processed);
  assert.equal(undo(view), true);
  assert.equal((await downloadBlob(state).text()).trim(), "");
  assert.equal(redo(view), true);
  assert.equal(await downloadBlob(state).text(), processed);
});

test("proposals are placed immediately after their respective fields", () => {
  const text = authorProposal.replace("{Proposed Author}", "{Proposed Author},\n  x-suggested-year = {2021}");
  const state = stateFor(text);
  assert.deepEqual(readFields(state.doc.toString()).map(field => field.name),
    ["author", "x-suggested-author", "year", "x-suggested-year"]);
  const ref = state.field(reviewField).references[0];
  assert.equal(ref.to, state.doc.length - 1);
});

test("moving proposals preserves later reference ranges and values", () => {
  const second = original.replace("example", "second");
  const text = authorProposal + "\n" + second;
  const state = createEditorState(text, [reference(authorProposal), reference(second, {
    key: "second", from: authorProposal.length + 1, to: text.trimEnd().length, original: second.trimEnd(), status: "not_found",
  })]);
  const ref = state.field(reviewField).references[1];
  assert.equal(state.doc.sliceString(ref.from, ref.to), second.trimEnd());
});

test("per-line revert restores only that field and can be undone", () => {
  let state = stateFor(processed.replace("Example", "Edited title"));
  const before = state.doc.toString();
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(revertLine(view, "example", state.doc.line(3).from), true);
  assert.match(state.doc.toString(), /year = \{2015\}/);
  assert.match(state.doc.toString(), /Edited title/);
  assert.equal(undo(view), true);
  assert.equal(state.doc.toString(), before);
});

test("reverting an added field removes it without changing other fields", () => {
  let state = stateFor(original.replace("year = {2015}", "year = {2015},\n  doi = {10.1000/example}"));
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(revertLine(view, "example", state.doc.line(4).from), true);
  assert.doesNotMatch(state.doc.toString(), /doi =/);
  assert.match(state.doc.toString(), /title = \{Example\}/);
});

test("separator commas do not appear as changes and commas inside values still do", () => {
  let state = stateFor(original.replace("year = {2015}", "year = {2015},"));
  assert.equal(changedLines(state.doc, state.field(reviewField).references[0]).size, 0);
  state = stateFor(original.replace("Example", "Example,"));
  assert.equal(changedLines(state.doc, state.field(reviewField).references[0]).size, 1);
});

test("adding annotations after the last field does not mark that field as changed", () => {
  const text = original.replace("year = {2015}", "year = {2015},\n  x-verification-status = {verified}");
  const state = stateFor(text);
  const lines = changedLines(state.doc, state.field(reviewField).references[0]);
  assert.equal(lines.has(state.doc.line(3).from), false);
  assert.equal(lines.has(state.doc.line(4).from), true);
});

test("a corrected last field shows its original once before added metadata", () => {
  const source = "@article{example,\n  journal = {Journal of Marketing Research}\n}\n";
  const text = source.replace("{Journal of Marketing Research}", "{Journal of Marketearch},\n  number = {4},\n  publisher = {SAGE Publications},\n  x-verification-status = {corrected},\n  x-verification-confidence = {1.00}");
  const state = stateFor(text, {original: source.trimEnd()});
  const lines = changedLines(state.doc, state.field(reviewField).references[0]);
  assert.deepEqual(lines.get(state.doc.line(2).from), ["  journal = {Journal of Marketing Research}"]);
  for (let number = 3; number <= 6; number++) assert.deepEqual(lines.get(state.doc.line(number).from), []);
  assert.deepEqual([...lines.values()].flat(), ["  journal = {Journal of Marketing Research}"]);
});

test("adjacent corrections keep originals with their fields when a field is inserted between them", () => {
  const source = "@article{example,\n  journal = {Old journal},\n  year = {2015}\n}\n";
  const text = source.replace("Old journal", "New journal").replace("  year = {2015}", "  number = {4},\n  year = {2024}");
  const state = stateFor(text, {original: source.trimEnd()});
  const lines = changedLines(state.doc, state.field(reviewField).references[0]);
  assert.deepEqual(lines.get(state.doc.line(2).from), ["  journal = {Old journal},"]);
  assert.deepEqual(lines.get(state.doc.line(3).from), []);
  assert.deepEqual(lines.get(state.doc.line(4).from), ["  year = {2015}"]);
});

test("multiline corrections show each original row only once", () => {
  const source = "@article{example,\n  author = {First Author and\n    Second Author},\n  year = {2020}\n}\n";
  const text = source.replace("First Author", "Changed First Author").replace("Second Author", "Changed Second Author and\n    Third Author");
  const state = stateFor(text, {original: source.trimEnd()});
  const originals = [...changedLines(state.doc, state.field(reviewField).references[0]).values()].flat();
  assert.deepEqual(originals, ["  author = {First Author and", "    Second Author},"]);
});

test("search skips excluded references and updates after keep and undo", () => {
  const first = original.replace("Example", "Search needle");
  const second = first.replace("example", "second");
  let state = createEditorState(first + "\n" + second, [reference(first, {status: "not_found"}), reference(second, {
    key: "second", from: first.length + 1, to: first.length + 1 + second.trimEnd().length,
  })]);
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  view.dispatch({effects: setSearchQuery.of(new SearchQuery({search: "needle"}))});
  const matches = () => Array.from(getSearchQuery(state).getCursor(state));
  assert.equal(matches().length, 1);
  assert.ok(matches()[0].from > first.length);
  view.dispatch({effects: maintainReference.of("example")});
  assert.equal(matches().length, 2);
  assert.equal(undo(view), true);
  assert.equal(matches().length, 1);
});

test("search uses current text rather than original comparison rows", () => {
  let state = stateFor(original.replace("Example", "Changed title"));
  state = state.update({effects: setSearchQuery.of(new SearchQuery({search: "Example", caseSensitive: true}))}).state;
  assert.equal(Array.from(getSearchQuery(state).getCursor(state)).length, 0);
  state = state.update({effects: setSearchQuery.of(new SearchQuery({search: "Changed title"}))}).state;
  assert.equal(Array.from(getSearchQuery(state).getCursor(state)).length, 1);
});

test("reference headings are numbered display widgets and never enter downloads", async () => {
  const state = stateFor();
  const headings = [];
  state.field(reviewField).decorations.between(0, state.doc.length, (from, _to, value) => {
    if (value.spec.widget?.constructor.name === "ReferenceHeading") headings.push({from, heading: value.spec.widget});
  });
  assert.equal(headings.length, 1);
  assert.equal(headings[0].from, 0);
  assert.equal(headings[0].heading.number, 1);
  assert.equal(headings[0].heading.key, "example");
  assert.equal(await downloadBlob(state).text(), processed);
});

test("cancelling acceptance restores the edited proposal and remains undoable", () => {
  let state = stateFor(authorProposal.replace("Proposed Author", "Reviewed Author"), {original: authorOriginal.trimEnd()});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), true);
  const accepted = state.doc.toString();
  assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
  const cancelled = state.doc.toString();
  assert.match(cancelled, /author = \{Original Author\}/);
  assert.match(cancelled, /x-suggested-author = \{Reviewed Author\}/);
  assert.equal(undo(view), true);
  assert.equal(state.doc.toString(), accepted);
  assert.equal(redo(view), true);
  assert.equal(state.doc.toString(), cancelled);
  assert.equal(acceptProposal(view, "example", "author"), true);
  assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
  assert.match(state.doc.toString(), /x-suggested-author = \{Reviewed Author\}/);
});

test("cancelling one acceptance preserves other edits and accepted proposals", () => {
  const text = authorProposal.replace("{Proposed Author}", "{Proposed Author},\n  x-suggested-year = {2025}");
  let state = stateFor(text, {original: authorOriginal.trimEnd()});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  const from = state.doc.toString().indexOf("Original Author");
  view.dispatch({changes: {from, to: from + "Original Author".length, insert: "Manual Author"}});
  assert.equal(acceptProposal(view, "example", "author"), true);
  assert.equal(acceptProposal(view, "example", "year"), true);
  assert.equal(revertLine(view, "example", state.doc.line(2).from), true);
  assert.match(state.doc.toString(), /author = \{Manual Author\}/);
  assert.match(state.doc.toString(), /x-suggested-author = \{Proposed Author\}/);
  assert.match(state.doc.toString(), /year = \{2025\}/);
  assert.doesNotMatch(state.doc.toString(), /x-suggested-year/);
  const year = readFields(state.doc.toString()).find(field => field.name === "year");
  assert.equal(revertLine(view, "example", year.nameFrom), true);
  assert.match(state.doc.toString(), /year = \{2020\}/);
  assert.match(state.doc.toString(), /x-suggested-year = \{2025\}/);
});

test("cancelling a proposal for a previously missing field restores only its suggestion", () => {
  const original = "@article{example,\n  title = {Example}\n}\n";
  const text = original.replace("title = {Example}", "title = {Example},\n  x-suggested-author = {Proposed Author}");
  let state = stateFor(text, {original: original.trimEnd()});
  const view = {get state() { return state; }, dispatch(transaction) { state = state.update(transaction).state; }};
  assert.equal(acceptProposal(view, "example", "author"), true);
  const field = readFields(state.doc.toString()).find(item => item.name === "author");
  assert.equal(revertLine(view, "example", field.nameFrom), true);
  assert.deepEqual(readFields(state.doc.toString()).map(item => item.name), ["title", "x-suggested-author"]);
  assert.equal(undo(view), true);
  assert.deepEqual(readFields(state.doc.toString()).map(item => item.name), ["title", "author"]);
});
