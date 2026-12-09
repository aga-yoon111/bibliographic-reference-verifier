import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import test from "node:test";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";

async function mountEditor(page, data) {
  await page.setContent(`<style>${await readFile(new URL("../static/style.css", import.meta.url), "utf8")}</style>
    <main><section class="workspace"><div class="toolbar"><div class="editor-actions"><button type="button" data-undo disabled>Undo</button><a data-download href="#">Download</a></div></div>
    <div id="bibtex-editor" class="editor"></div><span data-position></span>
    <script id="document-data" type="application/json">${JSON.stringify(data).replaceAll("<", "\\u003c")}</script></section></main>`);
  await page.addScriptTag({path: fileURLToPath(new URL("../static/app.bundle.js", import.meta.url))});
}

async function clickText(page, lineText, token, offset = 0) {
  const line = page.locator(".cm-line").filter({hasText: lineText});
  await line.scrollIntoViewIfNeeded();
  const point = await line.evaluate((element, {token, offset}) => {
    const range = document.createRange();
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (!node.parentElement.closest('[contenteditable="false"]') && node.textContent.includes(token)) break;
    }
    if (!node) throw new Error(`Editable text not found: ${token}`);
    const start = node.textContent.indexOf(token) + offset;
    range.setStart(node, start);
    range.setEnd(node, start + 1);
    const rect = range.getBoundingClientRect();
    return {x: rect.left + 1, y: (rect.top + rect.bottom) / 2};
  }, {token, offset});
  await page.mouse.click(point.x, point.y);
}

test("clicking and typing edits the selected field without removing line breaks", async () => {
  const missing = "@article{missing,\n  author = {Missing Author},\n  year = {1990}\n}\n\n";
  const found = "@article{found,\n  author = {Smith, Jane},\n  year = {2020}\n}\n";
  const references = [
    {key: "missing", from: 0, to: missing.trimEnd().length, original: missing.trimEnd(), status: "not_found"},
    {key: "found", from: missing.length, to: missing.length + found.trimEnd().length, original: found.trimEnd(), status: "verified"},
  ].map(ref => ({...ref, source: "crossref", confidence: 1, warnings: [], issues: []}));
  const data = {processed: missing + found, references, filename: "review.bib"};
  const browser = await chromium.launch({executablePath: process.env.BIB_TEST_BROWSER || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await mountEditor(page, data);
    const missingHeading = page.locator(".reference-heading").filter({hasText: "missing"});
    assert.equal(await missingHeading.locator(".status-badge").innerText(), "Not found");
    const undoButton = page.getByRole("button", {name: "Undo", exact: true});
    assert.equal(await undoButton.isDisabled(), true);
    await page.getByRole("button", {name: "Maintain not found reference"}).click();
    assert.equal(await missingHeading.locator(".status-badge").innerText(), "Not found · kept");
    assert.equal(await undoButton.isEnabled(), true);
    await undoButton.click();
    assert.equal(await missingHeading.locator(".status-badge").innerText(), "Not found");
    assert.equal(await page.getByRole("button", {name: "Maintain not found reference"}).count(), 1);
    assert.equal(await undoButton.isDisabled(), true);
    await clickText(page, "author = {Smith, Jane}", "Smith");
    await page.keyboard.type("Edited ");
    assert.equal(await page.locator(".cm-line").filter({hasText: "Edited Smith"}).count(), 1);
    assert.equal(await page.locator(".cm-line").filter({hasText: "year = {2020}"}).count(), 1);
    assert.match(await page.locator(".original-line").innerText(), /Smith, Jane.*\(original\)/s);
    await clickText(page, "year = {2020}", "2020", 3);
    await page.keyboard.press("Delete");
    await page.keyboard.type("1");
    const downloading = page.waitForEvent("download");
    await page.locator("[data-download]").click();
    const download = await downloading;
    assert.equal(await readFile(await download.path(), "utf8"), "\n\n" + found.replace("Smith", "Edited Smith").replace("2020", "2021"));
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("typing incomplete BibTeX changes only its own controls and leaves other references alone", async () => {
  const original = "@article{found,\n  author = {Smith},\n  title = {A title},\n  year = {2024},\n  journal = {A journal}\n}\n";
  const processed = original.replace("  title", "  x-suggested-author = {Jane Smith},\n  title");
  const second = original.replace("found", "second").replace("Smith", "Other Author");
  const references = [
    {key: "found", from: 0, to: processed.trimEnd().length, original: original.trimEnd()},
    {key: "second", from: processed.length + 1, to: processed.length + 1 + second.trimEnd().length, original: second.trimEnd()},
  ].map(ref => ({...ref, status: "verified", source: "crossref", confidence: 1, issues: [], warnings: []}));
  const browser = await chromium.launch({executablePath: process.env.BIB_TEST_BROWSER || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 1000}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await mountEditor(page, {processed: processed + "\n" + second, references, filename: "typing.bib"});
    assert.equal(await page.locator(".line-revert").count(), 0);
    await clickText(page, "author = {Smith}", "Smith}", 5);
    await page.keyboard.press("Delete");
    assert.deepEqual(await page.locator(".reference-changed").allTextContents(), ["−  author = {Smith,"]);
    assert.equal(await page.locator(".line-revert").count(), 1);
    assert.equal(await page.locator(".original-line").count(), 1);
    assert.equal(await page.getByRole("button", {name: "Accept author proposal"}).count(), 1);
    await page.getByRole("button", {name: "Revert this field to original"}).click();
    assert.equal(await page.locator(".line-revert").count(), 0);
    assert.equal(await page.locator(".original-line").count(), 0);
    await page.getByRole("button", {name: "Undo", exact: true}).click();
    assert.equal(await page.locator(".line-revert").count(), 1);
    await page.getByRole("button", {name: "Undo", exact: true}).click();
    assert.equal(await page.locator(".line-revert").count(), 0);
    const downloading = page.waitForEvent("download");
    await page.locator("[data-download]").click();
    const download = await downloading;
    assert.equal(await readFile(await download.path(), "utf8"), processed + "\n" + second);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("a journal correction shows one original row while added fields stay editable", async () => {
  const original = "@article{found,\n  year = {2021},\n  journal = {Journal of Marketing Research}\n}\n";
  const processed = original.replace("{Journal of Marketing Research}", "{Journal of Marketearch},\n  number = {4},\n  publisher = {SAGE Publications},\n  x-verification-status = {corrected},\n  x-verification-confidence = {1.00}");
  const references = [{key: "found", from: 0, to: processed.trimEnd().length, original: original.trimEnd(),
    status: "verified", source: "crossref", confidence: 1, warnings: [], issues: []}];
  const browser = await chromium.launch({executablePath: process.env.BIB_TEST_BROWSER || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}});
    await mountEditor(page, {processed, references, filename: "journal.bib"});
    const preview = page.locator(".original-line");
    assert.equal(await preview.count(), 1);
    assert.match(await preview.innerText(), /journal = \{Journal of Marketing Research\}/);
    assert.match(await preview.evaluate(element => element.previousElementSibling.textContent), /journal = \{Journal of Marketearch\}/);
    await clickText(page, "number = {4}", "4");
    await page.keyboard.type("1");
    assert.equal(await preview.count(), 1);
    const downloading = page.waitForEvent("download");
    await page.locator("[data-download]").click();
    const download = await downloading;
    assert.equal(await readFile(await download.path(), "utf8"), processed.replace("number = {4}", "number = {14}"));
  } finally {
    await browser.close();
  }
});

test("inline proposals and per-line revert work without changing row heights", async () => {
  const original = "@article{found,\n  author = {Original Author},\n  year = {2020}\n}\n";
  const processed = original.replace("year = {2020}", "year = {2020},\n  x-suggested-author = {Proposed Author}");
  const references = [{key: "found", from: 0, to: processed.trimEnd().length, original: original.trimEnd(),
    status: "needs_review", confidence: .96, source: "crossref", warnings: [], issues: ["author_count"],
    matched: {title: "Matched academic paper", authors: "Proposed Author", year: 2020, venue: "Example Journal", url: "https://doi.org/10.1000/example"}}];
  const browser = await chromium.launch({executablePath: process.env.BIB_TEST_BROWSER || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await mountEditor(page, {processed, references, filename: "proposal.bib"});
    assert.equal(await page.locator(".reference-heading .status-badge").innerText(), "Needs review");
    assert.match(await page.locator(".reference-summary").innerText(), /Match Confidence: 96%/);
    assert.deepEqual(await page.getByRole("list", {name: "Issues to review"}).getByRole("listitem").allTextContents(), ["Author count differs"]);
    assert.equal(await page.locator(".reference-proposal").count(), 1);
    const layout = await page.locator(".reference-proposal").evaluate(line => ({
      proposal: line.getBoundingClientRect().height,
      previous: line.previousElementSibling.getBoundingClientRect().height,
      previousText: line.previousElementSibling.textContent,
      button: line.querySelector("button").getBoundingClientRect().height,
    }));
    assert.match(layout.previousText, /author = \{Original Author\}/);
    assert.ok(Math.abs(layout.proposal - layout.previous) < .5, JSON.stringify(layout));
    assert.ok(layout.button <= layout.previous);
    const undoButton = page.getByRole("button", {name: "Undo", exact: true});
    assert.equal(await undoButton.isDisabled(), true);
    assert.equal(await page.getByRole("link", {name: "Matched academic paper"}).getAttribute("href"), "https://doi.org/10.1000/example");
    await clickText(page, "x-suggested-author", "Proposed Author");
    await page.keyboard.type("Reviewed ");
    await page.getByRole("button", {name: "Accept author proposal"}).click();
    assert.match(await page.locator(".reference-changed").first().innerText(), /author = \{Reviewed Proposed Author\}/);
    assert.equal(await page.locator(".reference-proposal").count(), 0);
    await page.locator(".reference-changed").first().hover();
    await page.locator(".reference-changed").first().getByRole("button", {name: "Revert this field to original"}).click();
    assert.equal(await page.locator(".cm-line").filter({hasText: "author = {Original Author}"}).count(), 1);
    assert.match(await page.locator(".reference-proposal").innerText(), /Reviewed Proposed Author/);
    assert.match(await page.locator(".reference-proposal").evaluate(line => line.previousElementSibling.textContent), /Original Author/);
    await undoButton.click();
    assert.match(await page.locator(".reference-changed").first().innerText(), /Reviewed Proposed Author/);
    assert.equal(await page.locator(".reference-proposal").count(), 0);
    await undoButton.click();
    assert.match(await page.locator(".reference-proposal").innerText(), /Reviewed Proposed Author/);
    assert.equal(await page.locator(".cm-line").filter({hasText: "author = {Original Author}"}).count(), 1);
    await undoButton.click();
    assert.doesNotMatch(await page.locator(".reference-proposal").innerText(), /Reviewed/);
    assert.equal(await undoButton.isDisabled(), true);
    await page.keyboard.press("Control+Shift+z");
    assert.match(await page.locator(".reference-proposal").innerText(), /Reviewed Proposed Author/);
    await page.getByRole("button", {name: "Accept author proposal"}).click();
    const downloading = page.waitForEvent("download");
    await page.locator("[data-download]").click();
    const saved = await readFile(await (await downloading).path(), "utf8");
    assert.match(saved, /author = \{Reviewed Proposed Author\}/);
    assert.doesNotMatch(saved, /x-suggested-author|Matched academic paper|\(original\)/);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("Ctrl+F finds included entries outside the viewport and headings identify each reference", async () => {
  let processed = "";
  const references = [];
  for (let index = 0; index < 81; index++) {
    const title = index === 0 ? "Excluded needle" : index === 80 ? "Distant included needle" : `Filler title ${index}`;
    const text = `@article{entry${index},\n  title = {${title}},\n  year = {2020}\n}\n\n`;
    references.push({key: `entry${index}`, from: processed.length, to: processed.length + text.trimEnd().length,
      original: text.trimEnd(), status: index ? "verified" : "not_found", confidence: 1, source: "crossref", issues: [], warnings: []});
    processed += text;
  }
  const browser = await chromium.launch({executablePath: process.env.BIB_TEST_BROWSER || undefined});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 900}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await mountEditor(page, {processed, references, filename: "search.bib"});
    assert.equal(await page.getByRole("heading", {name: "Reference 1 Not found entry0", exact: true}).count(), 1);
    assert.equal(await page.locator(".cm-line").filter({hasText: "Distant included needle"}).count(), 0);
    await page.locator(".toolbar").click();
    await page.keyboard.press("Control+f");
    const input = page.getByRole("searchbox", {name: "Find in included references"});
    await input.fill("needle");
    await input.press("Enter");
    const match = page.locator(".cm-searchMatch-selected");
    assert.equal(await match.innerText(), "needle");
    assert.match(await match.locator("..").innerText(), /Distant included needle/);
    const bounds = await match.boundingBox();
    assert.ok(bounds.y > 0 && bounds.y + bounds.height <= 900);
    assert.equal(await page.getByRole("heading", {name: "Reference 81 entry80", exact: true}).count(), 1);
    await input.press("Shift+Enter");
    assert.match(await page.locator(".cm-searchMatch-selected").locator("..").innerText(), /Distant included needle/);
    await input.press("Escape");
    assert.equal(await input.count(), 0);
    assert.equal(await page.getByRole("button", {name: "Undo", exact: true}).isDisabled(), true);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
