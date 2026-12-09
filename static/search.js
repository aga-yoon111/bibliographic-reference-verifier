import {EditorState} from "@codemirror/state";
import {runScopeHandlers} from "@codemirror/view";
import {SearchQuery, closeSearchPanel, findNext, findPrevious, getSearchQuery, search, setSearchQuery} from "@codemirror/search";
import {pendingRemoval, reviewField} from "./review.js";

function includedMatch(_match, state, from, to) {
  return !state.field(reviewField).references.some(ref => pendingRemoval(ref) && from < ref.to && to > ref.from);
}

function searchPanel(view) {
  const dom = document.createElement("div");
  dom.className = "file-search";
  const input = dom.appendChild(document.createElement("input"));
  input.type = "search";
  input.placeholder = "Find in included references";
  input.setAttribute("aria-label", "Find in included references");
  input.setAttribute("main-field", "true");
  input.value = getSearchQuery(view.state).search;
  input.addEventListener("input", () => view.dispatch({effects: setSearchQuery.of(new SearchQuery({search: input.value, literal: true}))}));
  dom.addEventListener("keydown", event => {
    if (runScopeHandlers(view, event, "search-panel")) event.preventDefault();
    else if (event.key === "Enter") {
      event.preventDefault();
      (event.shiftKey ? findPrevious : findNext)(view);
    }
  });
  for (const [label, command] of [["Previous", findPrevious], ["Next", findNext], ["Close search", closeSearchPanel]]) {
    const button = dom.appendChild(document.createElement("button"));
    button.type = "button";
    button.textContent = label === "Close search" ? "×" : label;
    button.setAttribute("aria-label", label);
    button.addEventListener("click", () => command(view));
  }
  return {dom, top: true, mount: () => input.select(), update(update) {
    const value = getSearchQuery(update.state).search;
    if (input.value !== value) input.value = value;
  }};
}

export function referenceSearch() {
  return [search({top: true, createPanel: searchPanel}), EditorState.transactionExtender.of(transaction => {
    if (!transaction.effects.length) return null;
    const query = transaction.effects.find(effect => effect.is(setSearchQuery))?.value || getSearchQuery(transaction.startState);
    // Reapply the filter after queries and keep/undo decisions alike.
    return {effects: setSearchQuery.of(new SearchQuery({...query, test: includedMatch}))};
  })];
}
