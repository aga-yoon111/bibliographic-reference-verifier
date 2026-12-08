import {EditorState, StateEffect, StateField, Text} from "@codemirror/state";
import {Decoration, EditorView, WidgetType} from "@codemirror/view";
import {presentableDiff} from "@codemirror/merge";
import {invertedEffects, isolateHistory} from "@codemirror/commands";
import {cancelProposalChanges, proposalChanges, readFields} from "./proposals.js";

export const maintainReference = StateEffect.define();
const excludeReference = StateEffect.define();
const recordAcceptance = StateEffect.define();
export const pendingRemoval = ref => ref.status === "not_found" && !ref.warnings.length && !ref.maintained;

const issueLabels = {
  author_count: "Author count differs",
  author_mismatch: "Authors differ from the matched publication",
  year_off_by_one: "Publication year differs by one year",
  doi_missing: "DOI is missing",
  doi_mismatch: "DOI differs from the matched publication",
  doi_points_to_different_work: "DOI points to another publication",
  venue_mismatch: "Publication venue differs",
  pages_mismatch: "Page range differs",
};

function issueLabel(issue) {
  if (issue.startsWith("missing_required:")) return `Missing required field: ${issue.split(":")[1]}`;
  return issueLabels[issue] || issue.replaceAll("_", " ").replace(/^./, character => character.toUpperCase());
}

function referenceCallout(ref) {
  if (ref.status === "needs_review") return "Needs review";
  if (ref.status !== "not_found") return null;
  if (ref.warnings.length) return "Lookup incomplete";
  return ref.maintained ? "Not found · kept" : "Not found";
}

function comparisonLines(text) {
  // Field separator commas are formatting, including those added before annotations.
  for (const field of readFields(text).reverse()) {
    if (text[field.to - 1] === ",") text = text.slice(0, field.to - 1) + text.slice(field.to);
  }
  return Text.of(text.split("\n").map(line => line.trim()));
}

// Positions belong to the editor document, and move with its transactions.
export function changedLines(doc, ref) {
  const originalLines = ref.original.replace(/\r\n?/g, "\n").split("\n");
  const current = Text.of(doc.sliceString(ref.from, ref.to).split("\n"));
  // The BibTeX writer uses tabs. Indentation is not a metadata correction.
  const before = comparisonLines(originalLines.join("\n"));
  const after = comparisonLines(current.toString());
  const lines = new Map();
  for (const change of presentableDiff(before.toString(), after.toString(), {timeout: 20})) {
    const original = originalLines.slice(before.lineAt(change.fromA).number - 1,
      before.lineAt(Math.max(change.fromA, change.toA - 1)).number).join("\n");
    const first = after.lineAt(change.fromB).number;
    const last = after.lineAt(Math.max(change.fromB, change.toB - 1)).number;
    for (let number = first; number <= last; number++) {
      const line = after.line(number);
      if (change.fromA === change.toA && line.to === change.fromB) continue;
      const position = doc.lineAt(ref.from + current.line(number).from).from;
      const added = change.fromA === change.toA && line.from >= change.fromB && line.to <= change.toB;
      lines.set(position, [...new Set([...(lines.get(position) || []), ...(added ? [] : [original])])]);
    }
  }
  return lines;
}

class OriginalLine extends WidgetType {
  constructor(text) { super(); this.text = text; }
  eq(other) { return this.text === other.text; }
  toDOM() {
    const wrapper = document.createElement("div");
    wrapper.className = "original-line";
    wrapper.contentEditable = "false";
    const preview = wrapper.appendChild(document.createElement("pre"));
    preview.textContent = this.text;
    const note = wrapper.appendChild(document.createElement("span"));
    note.textContent = "(original)";
    return wrapper;
  }
}

class ReferenceInfo extends WidgetType {
  constructor(ref) { super(); this.ref = ref; }
  eq(other) { return this.ref === other.ref; }
  toDOM(view) {
    const ref = this.ref;
    const info = document.createElement("div");
    info.className = "reference-info";
    if (ref.status === "needs_review") info.classList.add("needs-review");
    info.contentEditable = "false";
    const status = ref.maintained ? "Kept by you · not verified" : ref.warnings.length ? "Lookup incomplete" : ref.status.replaceAll("_", " ");
    const confidence = typeof ref.confidence === "number" ? `${Math.round(ref.confidence * 100)}%` : "unavailable";
    const details = info.appendChild(document.createElement("div"));
    const text = details.appendChild(document.createElement("span"));
    text.className = "reference-summary";
    text.textContent = `${ref.key} · ${status} · Source: ${ref.source || "none"} · Match Confidence: ${confidence}`;
    if (ref.issues.length || ref.warnings.length) {
      const issues = details.appendChild(document.createElement("div"));
      issues.className = "reference-issues";
      const label = issues.appendChild(document.createElement("strong"));
      label.textContent = "Issues to review";
      const list = issues.appendChild(document.createElement("ul"));
      list.setAttribute("aria-label", "Issues to review");
      for (const issue of ref.issues) {
        const item = list.appendChild(document.createElement("li"));
        item.textContent = issueLabel(issue);
        item.title = issue;
      }
      for (const warning of ref.warnings) {
        const item = list.appendChild(document.createElement("li"));
        item.textContent = `${warning.source}: ${warning.message}`;
      }
    }
    if (pendingRemoval(ref)) {
      const button = details.appendChild(document.createElement("button"));
      button.type = "button";
      button.textContent = "Maintain not found reference";
      button.addEventListener("click", () => view.dispatch({effects: maintainReference.of(ref.key), annotations: isolateHistory.of("full")}));
      const note = details.appendChild(document.createElement("span"));
      note.textContent = " Excluded from download until maintained.";
    }
    if (ref.matched) {
      const matched = info.appendChild(document.createElement("div"));
      matched.className = "matched-reference";
      const label = matched.appendChild(document.createElement("div"));
      label.textContent = "Matched publication";
      const title = matched.appendChild(document.createElement(ref.matched.url ? "a" : "span"));
      title.textContent = ref.matched.title || "Untitled publication";
      if (ref.matched.url) { title.href = ref.matched.url; title.target = "_blank"; title.rel = "noopener noreferrer"; }
      const citation = matched.appendChild(document.createElement("div"));
      citation.textContent = [ref.matched.authors, ref.matched.year, ref.matched.venue].filter(Boolean).join(" · ");
    }
    return info;
  }
}

class ReferenceHeading extends WidgetType {
  constructor(number, key, callout) { super(); this.number = number; this.key = key; this.callout = callout; }
  eq(other) { return this.number === other.number && this.key === other.key && this.callout === other.callout; }
  toDOM() {
    const card = document.createElement("div");
    card.className = "reference-heading";
    card.contentEditable = "false";
    card.setAttribute("role", "heading");
    card.setAttribute("aria-level", "2");
    const label = card.appendChild(document.createElement("strong"));
    label.textContent = `Reference ${this.number}`;
    if (this.callout) {
      card.classList.add(this.callout === "Not found" ? "not-found" : "needs-review");
      const badge = card.appendChild(document.createElement("span"));
      badge.className = "status-badge";
      badge.textContent = this.callout;
    }
    const key = card.appendChild(document.createElement("span"));
    key.textContent = this.key;
    return card;
  }
}

export function acceptProposal(view, key, field) {
  const ref = view.state.field(reviewField).references.find(item => item.key === key);
  if (!ref || pendingRemoval(ref)) return false;
  const changes = proposalChanges(view.state.doc, ref, field);
  if (!changes.length) return false;
  const doc = view.state.doc;
  const fields = readFields(doc.sliceString(ref.from, ref.to), ref.from);
  const target = fields.find(item => item.name === field);
  const proposal = fields.find(item => item.name === `x-suggested-${field}`);
  const acceptance = {before: target ? doc.sliceString(target.valueFrom, target.valueTo) : null,
    value: doc.sliceString(proposal.valueFrom, proposal.valueTo)};
  view.dispatch({changes, effects: recordAcceptance.of({key, field, acceptance}),
    userEvent: "input.proposal", annotations: isolateHistory.of("full")});
  view.focus?.();
  return true;
}

class ProposalAction extends WidgetType {
  constructor(key, field) { super(); this.key = key; this.field = field; }
  eq(other) { return this.key === other.key && this.field === other.field; }
  toDOM(view) {
    const row = document.createElement("span");
    row.className = "proposal-action";
    row.contentEditable = "false";
    const button = row.appendChild(document.createElement("button"));
    button.type = "button";
    button.textContent = "Accept";
    button.setAttribute("aria-label", `Accept ${this.field} proposal`);
    button.addEventListener("click", () => acceptProposal(view, this.key, this.field));
    return row;
  }
}

export function revertLine(view, key, position) {
  const ref = view.state.field(reviewField).references.find(item => item.key === key);
  if (!ref || pendingRemoval(ref)) return false;
  const doc = view.state.doc;
  const line = doc.lineAt(position);
  if (!changedLines(doc, ref).has(line.from)) return false;
  const field = readFields(doc.sliceString(ref.from, ref.to), ref.from).find(item =>
    doc.lineAt(item.nameFrom).number <= line.number && doc.lineAt(item.valueTo).number >= line.number);
  if (field && ref.accepted[field.name]) {
    const changes = cancelProposalChanges(doc, ref, field.name, ref.accepted[field.name]);
    if (!changes.length) return false;
    view.dispatch({changes, effects: recordAcceptance.of({key, field: field.name, acceptance: null}),
      userEvent: "input.revert", annotations: isolateHistory.of("full")});
    view.focus?.();
    return true;
  }
  let change;
  if (field) {
    const original = readFields(ref.original).find(item => item.name === field.name);
    change = original
      ? {from: field.valueFrom, to: field.valueTo, insert: ref.original.slice(original.valueFrom, original.valueTo)}
      : {from: field.from, to: field.to, insert: ""};
  } else {
    const originals = changedLines(doc, ref).get(line.from);
    change = originals.length ? {from: line.from, to: line.to, insert: originals.join("\n")}
      : {from: line.from, to: Math.min(line.to + 1, doc.length), insert: ""};
  }
  view.dispatch({changes: change, userEvent: "input.revert", annotations: isolateHistory.of("full")});
  view.focus?.();
  return true;
}

class LineRevert extends WidgetType {
  constructor(key, position) { super(); this.key = key; this.position = position; }
  eq(other) { return this.key === other.key && this.position === other.position; }
  toDOM(view) {
    const wrapper = document.createElement("span");
    wrapper.className = "line-revert";
    wrapper.contentEditable = "false";
    const button = wrapper.appendChild(document.createElement("button"));
    button.type = "button";
    button.textContent = "−";
    button.title = "Revert this field to original";
    button.setAttribute("aria-label", "Revert this field to original");
    button.addEventListener("click", () => revertLine(view, this.key, this.position));
    return wrapper;
  }
}

function reviewState(doc, references) {
  const decorations = [];
  // Insert display blocks before the next line, preserving the real line break.
  const belowLine = position => Math.min(doc.lineAt(position).to + 1, doc.length);
  for (const [index, ref] of references.entries()) {
    decorations.push(Decoration.widget({widget: new ReferenceHeading(index + 1, ref.key, referenceCallout(ref)), block: true, side: -1}).range(ref.from));
    const proposalLines = new Set();
    if (!pendingRemoval(ref)) {
      const fields = readFields(doc.sliceString(ref.from, ref.to), ref.from);
      for (const field of fields.filter(item => item.name.startsWith("x-suggested-"))) {
        for (let number = doc.lineAt(field.nameFrom).number; number <= doc.lineAt(Math.max(field.valueFrom, field.valueTo - 1)).number; number++) {
          const position = doc.line(number).from;
          proposalLines.add(position);
          decorations.push(Decoration.line({class: "reference-proposal"}).range(position));
        }
        decorations.push(Decoration.widget({widget: new ProposalAction(ref.key, field.name.slice(12)), side: 1}).range(doc.lineAt(field.valueTo).to));
      }
    }
    if (pendingRemoval(ref)) {
      for (let line = doc.lineAt(ref.from).number; line <= doc.lineAt(Math.max(ref.from, ref.to - 1)).number; line++) {
        decorations.push(Decoration.line({class: "reference-not-found"}).range(doc.line(line).from));
      }
    } else if (["verified", "needs_review"].includes(ref.status)) {
      for (const [position, originals] of changedLines(doc, ref)) {
        if (proposalLines.has(position)) continue;
        decorations.push(Decoration.line({class: "reference-changed"}).range(position));
        decorations.push(Decoration.widget({widget: new LineRevert(ref.key, position), side: -1}).range(position));
        if (originals.length) {
          decorations.push(Decoration.widget({widget: new OriginalLine(originals.join("\n")), block: true, side: -3}).range(belowLine(position)));
        }
      }
    }
    decorations.push(Decoration.widget({widget: new ReferenceInfo(ref), block: true, side: -2}).range(belowLine(ref.to)));
  }
  return {references, decorations: Decoration.set(decorations, true)};
}

export const reviewField = StateField.define({
  create: () => ({references: [], decorations: Decoration.none}),
  update(value, transaction) {
    const kept = transaction.effects.filter(effect => effect.is(maintainReference)).map(effect => effect.value);
    const excluded = transaction.effects.filter(effect => effect.is(excludeReference)).map(effect => effect.value);
    const decisions = transaction.effects.filter(effect => effect.is(recordAcceptance)).map(effect => effect.value);
    if (!transaction.docChanged && !kept.length && !excluded.length && !decisions.length) return value;
    const references = value.references.map(ref => {
      const accepted = {...ref.accepted};
      for (const decision of decisions.filter(item => item.key === ref.key)) {
        if (decision.acceptance) accepted[decision.field] = decision.acceptance;
        else delete accepted[decision.field];
      }
      return {...ref, accepted,
        from: transaction.changes.mapPos(ref.from, -1),
        to: transaction.changes.mapPos(ref.to, 1),
        maintained: !excluded.includes(ref.key) && (ref.maintained || kept.includes(ref.key)),
      };
    });
    return reviewState(transaction.newDoc, references);
  },
  provide: field => EditorView.decorations.from(field, value => value.decorations),
});

export function referenceReview(references) {
  return [
    reviewField.init(state => reviewState(state.doc, references.map(ref => ({...ref, maintained: false, accepted: {}})))),
    invertedEffects.of(transaction => transaction.effects.flatMap(effect => {
      if (effect.is(maintainReference)) return [excludeReference.of(effect.value)];
      if (effect.is(excludeReference)) return [maintainReference.of(effect.value)];
      if (effect.is(recordAcceptance)) {
        const {key, field} = effect.value;
        const ref = transaction.startState.field(reviewField).references.find(item => item.key === key);
        return [recordAcceptance.of({key, field, acceptance: ref?.accepted[field] || null})];
      }
      return [];
    })),
    EditorState.transactionFilter.of(transaction => {
      let blocked = false;
      for (const ref of transaction.startState.field(reviewField).references) {
        if (!pendingRemoval(ref)) continue;
        transaction.changes.iterChangedRanges((from, to) => {
          if ((from < ref.to && to > ref.from) || (from === to && from >= ref.from && from <= ref.to)) blocked = true;
        });
      }
      return blocked ? [] : transaction;
    }),
  ];
}

export function downloadText(state) {
  let text = state.doc.toString();
  for (const ref of [...state.field(reviewField).references].reverse()) {
    if (pendingRemoval(ref)) text = text.slice(0, ref.from) + text.slice(ref.to);
  }
  return text;
}
